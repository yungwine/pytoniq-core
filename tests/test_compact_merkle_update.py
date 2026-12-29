"""
When global version of the network (config param 8) is 19 or higher, blocks have BlockInfo.flags = 3 and
CompactMerkleUpdate instead of MERKLE_UPDATE. Neither mainnet nor testnet has such blocks yet, so here real blocks are rebuilt
according to https://github.com/ton-blockchain/ton/blob/v2026.12/crypto/block/block.tlb
"""
import pytest

from pytoniq_core.boc import Builder, Cell, CellTypes, begin_cell
from pytoniq_core.proof.check_proof import check_block_header_proof, ProofError
from pytoniq_core.tlb import Block, BlockError, CompactMerkleUpdate, MerkleUpdate, TlbError


# testnet block (0,8000000000000000,111206387)
BLOCK = 'te6ccuECFwEAA6oAABwAxADeAXACBAKgAzwDZgN4A94ERASQBNwFEgUtBgwGLgaEBtoHJgdHB04HVQQQEe9Vqv////0BAgMEAqCbx6mHAAAAAIQBBqDf8wAAAAAAAAAAAAAAAAAAAAAAayoEAAAAay3/5o3AAABrLf/mjcH1hSzVAAl8WwZPgjUGT2+1xAAAABMAAAAAAAAD7gUGAhG45I37Q7msoAQHCAqKBGefx0IRRGDBG6A1p7x0IwoXOpfsbVBS109krsAzo1eVYi5cGsVRdwe/t+UWBxWdKLle6t2IiiXtpUt2SWToBWECHwIfCQoDiUoz9v0Q0Eo23hRWoqWTz2J+T2vQYKqN06BD/vWUGRGpJQGuVx6hADdncDA9q42yW8g/HzpYbAKzfRaexK5Ll05SvkzbQBUWFgCYAABrLf/ICUQGT4I2z1CCD1OWAutmWZC9Hymy0bgH7DBUFkpHKHvdCS64UvV8B7/Pb1nbHjdZaYWuMpR3HKD+HpegcvnS6CNUpIkiIgCYAABrLf/XS4kGoN/y1/D+K1Skp+aqDrZd7sn2ugB9z3siWsRgJHK6Oe7A2s5xCoQ/PK0tIW5Oh//BZ0y/AabdAPL8QGJo+L1mlLn4sAIhfsKfEieuXEv2FPiRPXLiQAgUFAANABDuaygACCNbkCOv4v////0AAAAAAAAAAAAAAAAABqDf8gAAAABrKgP/AABrLf/XS4kGT4I1IAsODCNbkCOv4v////0AAAAAAAAAAAAAAAAABqDf8wAAAABrKgQAAABrLf/mjcEGT4I1IA0ODyhIAQHb8q8MHlsTbaWxQz7NIrYSmvWKUyBhSkV9dXTrd8nL6AABKEgBAbwjR6asGN+T9vmEoFTFtz/lbmC74z0CEILb0b7QgzaiAAEBLwAAAAAAAAAAYAAAAAAAAAAAgAAAAAAAQBAiEfn7CnxInrlxMBMUAdkAAAAAAAAAAP//////////fsKfEieuXEwAzAT3iWuNwhAABrLf/ICUQGT4I2z1CCD1OWAutmWZC9Hymy0bgH7DBUFkpHKHvdCS64UvV8B7/Pb1nbHjdZaYWuMpR3HKD+HpegcvnS6CNUpIkiIoFAIZr0AAAAAAAAAAAyfBGxESAFFQAAay3/10uHUThRoP3GtDsw5M+DmO0sUJNCbWcmKIc5L7FgLDa431mABRQAAGst/8gJQ///////////////////////////////////////////goSAEBHeJxaUXjhw2YPwWaxRkA/lttsSERplNmwV8iqKLV7a8CHQAboAAAAGRA3gtrObeD4AQAAwAgAAECTWmEUQ=='

# shard_proof from liteServer.accountState: proofs of the mainnet masterchain block 114268951 header and of its state
SHARD_PROOF = 'te6ccgECGQIABLkBAAlGA10sEZ9vin/BkeyrvuI8NN803nki7ei11gVNdYe0liXzAgYCCUYD5HBgRNLej6wNYgSzxQkkci7U8n+e/bZMD6IDLVjSYHwAFhEkW5Ajr+L///8RAP////8AAAAAAAAAAAbPmxcAAAABay9b3wAAckPkJOsEBs+bFGADBAUGKEgBAXscMQt3NaQJa077nq/QTU+Zx6mZCqVgMcJ1hVE1XDWyAAEoSAEB2TK1d6jnwHH2BG7SmhQQCngUZMcU9GnWiI8m4M7msY8CBSIzAAAAAAAAAAD//////////4I12H9UrbPa+CgHCCRVzCaqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqsJNRZwXWVZ0PgkKCwwoSAEBpafSQFfYZDslJ3CdmGzaOEatyz7dwy0o7CH2nhfbqu8AAShIAQFk8hdFLhWZfb7wTiKK1co+Gl8GS1cjx/L6MFoMSyxplwH/AQPQQA0oSAEBFwwfwBngHaIv58oMApnjnAgE6wAaomjDIOgY/nMWy5wAFCK/AAHXQCIQAA2vCWAADkh8grUYiAADkg/MyKwgNnvaOwFf2/cisRJdEOQQhFYOW+yrj2hH/jQ/sSq0CW5V+sonlzCj61A5AUvZVbcf1VPuimvRfZOeG7LFVbG24n47+pi+DxAoSAEBsg42o7NqTN7mARBsZC6QcYsKWNryAHU9uzGJ+Va0lLYAAQHbUDjbouA2fNi4AAOSHyCtRgAAA5IfIK1GmOvHI6iV8zOEZIzizoaWYh+Sjn/plTRpPZrrYpF5qFf5gwgB1X7BAP/QtiKWaMDYby7gfJjyoo7p5Ry2Qg4pH0CAAG4YtAAAAAAAAAAANnzYo1l63voOABNDvr4swh3NZQAgKEgBAZf1hmat7LCcPewWJI546h66bPFCC5RJhPw4V86/fOQtABsoSAEBYLkov2A3CeUnBob6xIaEHHQg6jdQk9LLehQY8PF87ogAEiQQEe9Vqv///xESExQVAaCbx6mHAAAAAAQBBs+bFwAAAAEA/////wAAAAAAAAAAay9b3wAAckPkJOsAAAByQ+Qk6wS3IUIIAA2vCQbPmxQGz3tHxAAAABMAAAAAAAAD7hYoSAEBjCXAfsFBls1bdQqnzaGqYHKVDNLAKImuLz6pfdI0Hz4AAyqKBKaKTI2KT5+uPdY90/JxRD9LSForZlVxOYikWdTaAVY9XSwRn2+Kf8GR7Ku+4jw03zTeeSLt6LXWBU11h7SWJfMCBgIGFxgoSAEBF6VlW+eU07jkAPr/CAcc9zqAZkgRYZHDsULuY8D9IA4ABwCYAAByQ+QVqMQGz5sWLcxnvMbDfSGY/9fiY6nz4ni5qvMQbbzLGU24xAtN+mgmU6wtLEzbcMhjGeitLcanhWbHMaZIQK/1e6IJfHBhuWiMAQOmikyNik+frj3WPdPycUQ/S0haK2ZVcTmIpFnU2gFWPX/I1VBfXzowC9h51H79ZemLfYhv9ehfjyJQATT2fFn7AgYAFGiMAQNdLBGfb4p/wZHsq77iPDTfNN55Iu3otdYFTXWHtJYl84wcV+zanWCkWTT7P2TC4OFIAeSskjuIV74DR1FnkqozAgYAFA=='


def replace_refs(block: Cell, info: Cell, state_update: Cell) -> Cell:
    return Cell(block.bits, [info, block[1], state_update, block[3]])


def set_flags(info: Cell, flags: int) -> Cell:
    assert info.bits[72:80].to01() == '00000001'
    bits = info.bits.copy()
    bits[72:80] = begin_cell().store_uint(flags, 8).end_cell().bits
    return Cell(bits, info.refs)


def pruned_branch(cell: Cell) -> Cell:
    return Builder(type_=CellTypes.pruned_branch).store_uint(1, 8).store_uint(1, 8) \
        .store_bytes(cell.get_hash(0)).store_uint(cell.get_depth(0), 16).end_cell()


def merkle_proof(root: Cell) -> Cell:
    return Builder(type_=CellTypes.merkle_proof).store_uint(3, 8) \
        .store_bytes(root.get_hash(0)).store_uint(root.get_depth(0), 16).store_ref(root).end_cell()


def to_v19(block: Cell) -> Cell:
    update = block[2]
    old_compact = begin_cell().store_uint(0, 32).store_bit(1).end_cell()  # its content is not parsed
    # tag, hashes and depths are the same as in MERKLE_UPDATE, but the cell is ordinary
    return replace_refs(block, set_flags(block[0], 3), Cell(update.bits, [old_compact, merkle_proof(update[1])]))


def test_block():
    root = Cell.one_from_boc(BLOCK)
    old = Block.deserialize(root.begin_parse())
    new = Block.deserialize(Cell.one_from_boc(to_v19(root).to_boc()).begin_parse())

    assert (old.info.flags, new.info.flags) == (1, 3)
    assert old.info.seqno == new.info.seqno == 111206387
    assert old.info.gen_software.version == new.info.gen_software.version

    assert isinstance(old.state_update, MerkleUpdate)
    assert isinstance(new.state_update, CompactMerkleUpdate)
    assert new.state_update.old_hash == old.state_update.old_hash == root[2][0].get_hash(0)
    assert new.state_update.new_hash == old.state_update.new_hash == root[2][1].get_hash(0)
    assert new.state_update.new.shard_state_unsplit.seq_no == old.state_update.new.shard_state_unsplit.seq_no == 111206387


def test_block_proof():
    header = to_v19(Cell.from_boc(SHARD_PROOF)[0][0])
    block = Block.deserialize(header.begin_parse())
    assert block.info.flags == 3
    assert block.state_update.new_hash == header[2][1][0].get_hash(0)
    assert block.state_update.new.shard_state_unsplit is None

    without_update = replace_refs(header, header[0], pruned_branch(header[2]))
    assert without_update.get_hash(0) == header.get_hash(0)
    assert Block.deserialize(without_update.begin_parse()).state_update is None


def test_block_unknown_flags():
    root = Cell.one_from_boc(BLOCK)
    with pytest.raises(BlockError):
        Block.deserialize(replace_refs(root, set_flags(root[0], 4), root[2]).begin_parse())


def test_compact_merkle_update():
    state = begin_cell().store_uint(1, 8).end_cell()
    old_compact = begin_cell().store_uint(2, 8).end_cell()

    def update(tag: int, new: Cell) -> Cell:
        return begin_cell().store_uint(tag, 8).store_bytes(b'\x05' * 32).store_bytes(b'\x06' * 32).store_uint(7, 16).store_uint(8, 16) \
            .store_ref(old_compact).store_ref(new).end_cell()

    result = CompactMerkleUpdate.deserialize(update(4, merkle_proof(state)), lambda cell_slice: cell_slice.load_uint(8))
    assert (result.old_hash, result.new_hash, result.old_depth, result.new_depth) == (b'\x05' * 32, b'\x06' * 32, 7, 8)
    assert (result.old_compact, result.new) == (old_compact, 1)

    assert CompactMerkleUpdate.deserialize(update(4, pruned_branch(state)), Cell.one_from_boc).new is None
    assert CompactMerkleUpdate.deserialize(pruned_branch(state), Cell.one_from_boc) is None
    for invalid in update(5, merkle_proof(state)), update(4, state):
        with pytest.raises(TlbError):
            CompactMerkleUpdate.deserialize(invalid, Cell.one_from_boc)


def test_state_hash():
    block, state = [proof[0] for proof in Cell.from_boc(SHARD_PROOF)]
    for root in block, to_v19(block):
        assert check_block_header_proof(root, root.get_hash(0), store_state_hash=True) == state.get_hash(0)


@pytest.mark.parametrize('spoil', [
    lambda bits, refs: Cell(bits, refs, CellTypes.library_ref),
    lambda bits, refs: Cell(bits + bits[:1], refs),
    lambda bits, refs: Cell(bits, refs + refs[:1]),
    lambda bits, refs: Cell(~bits[:1] + bits[1:], refs),
    lambda bits, refs: Cell(bits[:264] + ~bits[264:265] + bits[265:], refs),
    lambda bits, refs: Cell(bits, [refs[0], refs[1][0]]),
], ids=['type', 'size', 'refs', 'tag', 'new_hash', 'new is not a proof'])
def test_state_hash_invalid_update(spoil):
    root = to_v19(Cell.one_from_boc(BLOCK))
    invalid = replace_refs(root, root[0], spoil(root[2].bits, root[2].refs))
    with pytest.raises(ProofError):
        check_block_header_proof(invalid, invalid.get_hash(0), store_state_hash=True)
