import pytest

from pytoniq_core.boc import Builder, Cell
from pytoniq_core.boc.exotic import CellTypes
from pytoniq_core.tlb.account import AccountBlock
from pytoniq_core.tlb.block import BlockInfo
from pytoniq_core.tlb.utils import HashUpdate


def prune(cell: Cell) -> Cell:
    return (Builder(type_=CellTypes.pruned_branch)
            .store_uint(CellTypes.pruned_branch, 8)
            .store_uint(1, 8)
            .store_bytes(cell.get_hash(0))
            .store_uint(cell.get_depth(0), 16)
            .end_cell())


def ext_blk_ref(seqno: int) -> Cell:
    return (Builder()
            .store_uint(1000, 64)
            .store_uint(seqno, 32)
            .store_bytes(b'\x11' * 32)
            .store_bytes(b'\x22' * 32)
            .end_cell())


def block_info(prev_ref: Cell, after_merge: int = 0, prev_vert_ref: Cell = None, master_ref: Cell = None) -> Cell:
    vert = int(prev_vert_ref is not None)
    builder = (Builder()
               .store_bytes(b'\x9b\xc7\xa9\x87')
               .store_uint(0, 32)  # version
               .store_bit_int(int(master_ref is not None))  # not_master
               .store_bit_int(after_merge)
               .store_bits('00000')  # before_split .. key_block
               .store_bit_int(vert)  # vert_seqno_incr
               .store_uint(0, 8)  # flags
               .store_uint(101, 32)  # seq_no
               .store_uint(vert, 32)  # vert_seq_no
               .store_bits('00')  # shard_ident
               .store_uint(0, 6)
               .store_int(-1, 32)
               .store_uint(0, 64)
               .store_uint(1700000000, 32)  # gen_utime
               .store_uint(2000, 64)  # start_lt
               .store_uint(2001, 64)  # end_lt
               .store_uint(0, 32)
               .store_uint(0, 32)
               .store_uint(0, 32)
               .store_uint(77, 32))  # prev_key_block_seqno
    if master_ref is not None:
        builder.store_ref(master_ref)
    builder.store_ref(prev_ref)
    if prev_vert_ref is not None:
        builder.store_ref(prev_vert_ref)
    return builder.end_cell()


def account_block(state_update: Cell) -> Cell:
    transaction = Builder().store_uint(7, 4).end_cell()
    return (Builder()
            .store_uint(5, 4)
            .store_bytes(b'\x33' * 32)
            .store_bits('10')  # hml_long
            .store_uint(64, 7)
            .store_uint(555, 64)
            .store_coins(0)
            .store_bit_int(0)
            .store_ref(prune(transaction))
            .store_ref(state_update)
            .end_cell())


def test_block_info_prev_ref():
    info = BlockInfo.deserialize(block_info(ext_blk_ref(100)).begin_parse())
    assert info.prev_ref.prev.seqno == 100
    assert info.prev_ref.prev.root_hash == b'\x11' * 32


@pytest.mark.parametrize('after_merge', [0, 1])
def test_block_info_pruned_prev_ref(after_merge):
    prev = ext_blk_ref(100)
    if after_merge:
        prev = Builder().store_ref(prev).store_ref(ext_blk_ref(99)).end_cell()

    info = BlockInfo.deserialize(block_info(prune(prev), after_merge).begin_parse())
    assert info.prev_ref is None
    assert info.seqno == 101
    assert info.prev_key_block_seqno == 77


def test_block_info_pruned_prev_vert_ref():
    info = BlockInfo.deserialize(block_info(ext_blk_ref(100), prev_vert_ref=prune(ext_blk_ref(50))).begin_parse())
    assert info.prev_ref.prev.seqno == 100
    assert info.prev_vert_ref is None


@pytest.mark.parametrize('pruned', ['prev1', 'prev2'])
def test_block_info_pruned_merge_ref(pruned):
    refs = {'prev1': ext_blk_ref(100), 'prev2': ext_blk_ref(99)}
    refs[pruned] = prune(refs[pruned])
    prev = Builder().store_ref(refs['prev1']).store_ref(refs['prev2']).end_cell()

    prev_ref = BlockInfo.deserialize(block_info(prev, after_merge=1).begin_parse()).prev_ref
    assert getattr(prev_ref, pruned) is None
    if pruned == 'prev1':
        assert prev_ref.prev2.seqno == 99
    else:
        assert prev_ref.prev1.seqno == 100


def test_block_info_master_ref():
    info = BlockInfo.deserialize(block_info(ext_blk_ref(100), master_ref=ext_blk_ref(50)).begin_parse())
    assert info.master_ref.master.seqno == 50

    info = BlockInfo.deserialize(block_info(ext_blk_ref(100), master_ref=prune(ext_blk_ref(50))).begin_parse())
    assert info.master_ref is None
    assert info.prev_ref.prev.seqno == 100


def test_account_block_state_update():
    block = AccountBlock.deserialize(account_block(HashUpdate(b'\x44' * 32, b'\x55' * 32).serialize()).begin_parse())
    assert block.state_update.old_hash == b'\x44' * 32
    assert block.state_update.new_hash == b'\x55' * 32


def test_account_block_pruned_state_update():
    block = AccountBlock.deserialize(account_block(prune(HashUpdate(b'\x44' * 32, b'\x55' * 32).serialize())).begin_parse())
    assert block.state_update is None
    assert block.account_addr == '33' * 32
    assert list(block.transactions[0]) == [555]
