import base64

import pytest

from pytoniq_core.boc import Cell, begin_cell
from pytoniq_core.boc.exotic import CellTypes
from pytoniq_core.proof.check_proof import ProofError, check_block_header_proof, check_shard_proof, get_new_state_hash
from pytoniq_core.tl.block import BlockIdExt
from pytoniq_core.tlb import Block, CompactMerkleUpdate, MerkleUpdate, TlbError
from pytoniq_core.tlb.utils import deserialize_state_update

# testnet block of global version 19
BLOCK_ID = BlockIdExt(
    workchain=0, shard=-9223372036854775808, seqno=112870845,
    root_hash='f6d5c72134f07050cd88ba55f8d44e9e2f38ba9c084420396f1efeb149abc403',
    file_hash='182ad547a1e3288559391320fa829b6bb5dc406fff4966d8974346368d399071',
)
BLOCK = 'te6ccuECFAEAAyoAABwAxADeAXACBAKgAzwDZgN4A4gD1AQ6BHAEigVqBdoGJgZHBk4GVQQQEe9Vqv////0BAgMEAqCbx6mHAAAAAIQDBrpFvQAAAAAAAAAAAAAAAAAAAAAAazQuwAAAbLJ1metAAABssnWZ60FBbL7YAAmISAZo8sQGaN1NxAAAABMAAAAAAAAD7gUGAhG45I37Q7msoAQHCAKKBA0GLp86eNkVMRI4Q8D4pqiRA1Pd3/MhOkaa+hLuruN7igOaGl9sJ364cMSKfH6u7qRcNDXyQTD5DdyqIFxeDG0CHwIfCQoDiUoz9v2eEaS3Y3+o7JVMkSHOMeDmA6+w2lSttPgTRekYxn3xkyPigv5nh0oOf+kB5NeFV/QGuE0Fc9WBeajvjbvwyjk2QBITEwCYAABssnV7ZsQGaPLE4BhrsBNF6Nd9RwbVQa/7Ff9Jxt8/bi7tUFF8+t/x2Ai7+8/fJugTYXXEbeubnl1DGDWAk8vQA2XjVIH2+EKo9QCYAABssnWKqQEGukW8xGU5+Y0VeyEsA/cMHlOVI6/ju5KwEJBPGTTJnwIxFSHercZ4oAEMbhbtNd0+doxnNXsv9P+bsi58qKp2KeiAkwIhfpXiFongxQv0rxC0TwYoQAgREQANABDuaygACAAL0AAAAABRCUYDigOaGl9sJ364cMSKfH6u7qRcNDXyQTD5DdyqIFxeDG0CHwsjW5Ajr+L////9AAAAAAAAAAAAAAAAAAa6Rb0AAAAAazQuwAAAbLJ1metBBmjyxCAMDQ4BLwAAAAAAAAAAYAAAAAAAAAAAgAAAAAAAQA8iEfn6V4haJ4MUMBARAdkAAAAAAAAAAP//////////fpXiFongxQwAzvyz6d6SPJAABssnV7ZsQGaPLE4BhrsBNF6Nd9RwbVQa/7Ff9Jxt8/bi7tUFF8+t/x2Ai7+8/fJugTYXXEbeubnl1DGDWAk8vQA2XjVIH2+EKo9YEQBrsEAAAAAAAAAAAzR5YgAANlk6vbNh///////////////////////////////////////////AKEgBAdwFRWlJBuUIv8ujQHt0JrMKXr4RONkTDJjSJUGHMGLsAh0AG6AAAABkQN4Lazm3g+AEAAMAIAABAonOI6M='

# shard proof of liteServer.accountState, both masterchain cells are pruned
MC_BLOCK_ID = BlockIdExt(
    workchain=-1, shard=-9223372036854775808, seqno=107541192,
    root_hash='d6f6d248fd58166ee392dc81982d7f317d9cd756fd2a1290887f24c6b9989e0b',
    file_hash='32001ccc6596024c08b163b3d0d9b314852433640bb6034f81f52fc22fe81a63',
)
SHARD_BLOCK_ID = BlockIdExt(
    workchain=0, shard=-9223372036854775808, seqno=112870846,
    root_hash='1fbbb66bd9cf70fb1bf4e6f42609389cac0613f1e4d984e0a4c474857c0ee568',
    file_hash='dc9bd70c2d1561ca45b3b38c5cffdd654e08ee56a02d730be4d0a918e6eccba3',
)
SHARD_PROOF = 'te6ccgECGgIABLYBAAlGA/sPkonEoCiqsPxEphywZVEhh/0BFW+l839ziPUxtJSLARQCCUYD1vbSSP1YFm7jktyBmC1/MX2c11b9KhKQiH8kxrmYngsAGBEkW5Ajr+L////9AP////8AAAAAAAAAAAZo8sgAAAAAazQuwAAAbLJ1uG/EBmjyxWADBAUGKEgBAZ3i86v8E740Dia8BahdDif17HaSQhBGhvb08FTj+WuIAAEoSAEBBToufOpMFueJrQdSj2JfPKS+qYtXOSv1AtR30TbIt0gBEyIzAAAAAAAAAAD//////////4SI3O6J4MIruCgHCCRVzCaqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqsJLuWhQNE5tLgkKCwwoSAEBFzJVbx+9V63+Y4DNw1E76a+h+b2a7x9NMfl6KdksMh0AAihIAQEhbPMPBM32700uK72KnwTw60HX0DgenGXbaxE1I68U9gAmAQPQQA0oSAEBjGRqmoECKDJSkw3IwwI+xWHWpwBM7UK8HRIjCJtRtREAFCK/AAFGHdiYAAmCymAADZZOtSWwiAADZYluNKIgM0bqbNEp6/+1d6dgQJdpB8QKMFzv8Lq21BWrrzWjy6s8QheQSQQWcM2QYLivaYHXnCz4IHcNrCjRAfwGxZ+jfiGN7cC+DxAoSAEBuhXzZSQV+R0RsKS3BzR9njH0qDaC/PTa6KHARQMiOPgAAgHbUDXSLfAzR5ZAAANlk61JbAAAA2WTrUlsIP3ds17Oe4fY36c3oTBJxOVgMJ+PJswnBSYjpCvgdytG5N64YWirDlItnZxi5/7rKnBHcrUBa5hfJoVIxzdmXRiAAExCRAAAAAAAAAAAM0eWK1mhdgIOABNDu7K2Yh3NZQAgKEgBAQkgWmONOZBeva88YRFAlS+J9pkhJPje0hK0DWUzcmFtABsoSAEBECoZlVMn8ZgDNhCgZytEUSZxNx6JcztFLKPudPDPFGUAESQQEe9Vqv////0SExQVAaCbx6mHAAAAAAQDBmjyyAAAAAAA/////wAAAAAAAAAAazQuwAAAbLJ1uG/AAABssnW4b8TB+AYbAAmCygZo8sUGaN1NxAAAABMAAAAAAAAD7hYoSAEBA8u4FjMtxAXRQvb0dVF1oGP1drk+rbGqQ0q0MHiaOWwABCKKBAWddGl/xrwLzt+CR2Oj3WXkVV9zpdAM8ozEejh+dIiI+w+SicSgKKqw/ESmHLBlUSGH/QEVb6Xzf3OI9TG0lIsBFAEUFxgoSAEBuIvQtXeuKsHv9nEl9C5Wt9tlihch9Lwnoh2dFEFc6yQABwCYAABssnWpLYQGaPLHtIt25iAwzVM8cn1NalFjlTGAh5ZF8tRREbenisnrRvktP+3I9eCx824btdZ2H+9ZLl1VO6ztiX/5gxf7r2VBxwA50AAAAABfF112kBttt6ACtVVVVP/4APVXgDVasCApRgP7D5KJxKAoqrD8RKYcsGVRIYf9ARVvpfN/c4j1MbSUiwEUGWiMAQP7D5KJxKAoqrD8RKYcsGVRIYf9ARVvpfN/c4j1MbSUi1vDB6UgfFTbl7nW6FfIsU+Wi8LguNrhOZ4EPy9ser+IARQAFQ=='


def replace_ref(cell: Cell, index: int, ref: Cell) -> Cell:
    refs = list(cell.refs)
    refs[index] = ref
    return Cell(cell.bits, refs, cell.type_)


def flip_bit(cell: Cell, index: int) -> Cell:
    bits = cell.bits.copy()
    bits[index] = not bits[index]
    return Cell(bits, cell.refs, cell.type_)


def pruned_branch(hash_: bytes, depth: int) -> Cell:
    bits = begin_cell().store_uint(0x0101, 16).store_bytes(hash_).store_uint(depth, 16).end_cell().bits
    return Cell(bits, [], CellTypes.pruned_branch)


@pytest.fixture
def block() -> Cell:
    return Cell.one_from_boc(BLOCK)


def test_compact_block(block):
    result = Block.deserialize(block.begin_parse())
    assert result.info.flags == 3
    assert result.info.seqno == BLOCK_ID.seqno
    assert result.info.gen_software.version == 19

    update = result.state_update
    assert isinstance(update, CompactMerkleUpdate)
    assert update.new.shard_state_unsplit.seq_no == BLOCK_ID.seqno
    assert check_block_header_proof(block, BLOCK_ID.root_hash, True) == update.new_hash


def test_compact_shard_proof():
    header, state = Cell.from_boc(SHARD_PROOF)
    assert check_block_header_proof(header[0], MC_BLOCK_ID.root_hash, True) == state[0].get_hash(0)
    assert check_shard_proof(SHARD_PROOF, MC_BLOCK_ID, SHARD_BLOCK_ID) is not None


@pytest.mark.parametrize('prefix', ['11ef55aa', '9bc7a987', '04059d74697fc6bc0b'], ids=['block', 'block_info', 'state_update'])
def test_invalid_shard_proof(prefix):
    prefix = bytes.fromhex(prefix)
    proof = base64.b64decode(SHARD_PROOF)
    assert proof.count(prefix) == 1
    with pytest.raises(ProofError):
        check_shard_proof(proof.replace(prefix, bytes(len(prefix))), MC_BLOCK_ID, SHARD_BLOCK_ID)


def test_merkle_update_block(block):
    # the same block in the format used before version 19
    update = CompactMerkleUpdate.deserialize(block[2])
    old_update = Cell(block[2].bits, [pruned_branch(update.old_hash, update.old_depth), block[2][1][0]], CellTypes.merkle_update)
    old_block = replace_ref(replace_ref(block, 0, flip_bit(block[0], 72 + 6)), 2, old_update)

    result = Block.deserialize(old_block.begin_parse())
    assert result.info.flags == 1
    assert isinstance(result.state_update, MerkleUpdate)
    assert result.state_update.new.shard_state_unsplit.seq_no == BLOCK_ID.seqno
    assert check_block_header_proof(old_block, old_block.hash, True) == update.new_hash


def test_block_with_pruned_update(block):
    pruned_block = replace_ref(block, 2, pruned_branch(block[2].hash, block[2].get_depth()))
    assert pruned_block.get_hash(0) == BLOCK_ID.root_hash
    assert Block.deserialize(pruned_block.begin_parse()).state_update is None
    with pytest.raises(ProofError):
        check_block_header_proof(pruned_block, BLOCK_ID.root_hash, True)


def test_unknown_flags(block):
    info = flip_bit(block[0], 72 + 5)
    with pytest.raises(TlbError):
        Block.deserialize(replace_ref(block, 0, info).begin_parse())


@pytest.mark.parametrize('bit', [0, 8 + 256, 8 + 512 + 16], ids=['tag', 'new_hash', 'new_depth'])
def test_invalid_compact_update(block, bit):
    invalid = flip_bit(block[2], bit)
    with pytest.raises(TlbError):
        CompactMerkleUpdate.deserialize(invalid)
    with pytest.raises(ProofError):
        get_new_state_hash(invalid)


def test_compact_update_invalid_size(block):
    update = block[2]
    extra_bit = Cell(update.bits + update.bits[:1], update.refs)
    extra_ref = Cell(update.bits, update.refs + update.refs[:1])
    for invalid in extra_bit, extra_ref:
        with pytest.raises(TlbError):
            CompactMerkleUpdate.deserialize(invalid)


def test_compact_update_without_proof(block):
    update = block[2]
    for new in update[1][0], pruned_branch(update[1].hash, update[1].get_depth()):
        with pytest.raises(ProofError):
            get_new_state_hash(replace_ref(update, 1, new))


def test_merkle_update():
    old, new = begin_cell().store_uint(1, 8).end_cell(), begin_cell().store_uint(2, 8).end_cell()
    bits = begin_cell().store_uint(4, 8).store_bytes(old.hash).store_bytes(new.hash).store_uint(0, 32).end_cell().bits
    cell = Cell(bits, [old, new], CellTypes.merkle_update)

    update = deserialize_state_update(cell, lambda cs: cs.load_uint(8))
    assert isinstance(update, MerkleUpdate)
    assert (update.old, update.new) == (1, 2)
    assert get_new_state_hash(cell) == new.hash
