import hashlib

import pytest
from nacl.signing import SigningKey

from pytoniq_core.proof.check_proof import ProofError, calculate_node_id_short, check_block_signatures
from pytoniq_core.tl.block import BlockIdExt
from pytoniq_core.tl.generator import TlGenerator
from pytoniq_core.tlb.config import SigPubKey, ValidatorDescr

SCHEMAS = TlGenerator.with_default_schemas().generate()
KEYS = [SigningKey(bytes([i]) * 32) for i in range(1, 5)]
NODES = [ValidatorDescr('validator', SigPubKey(bytes(key.verify_key)), 1) for key in KEYS]
BLOCK = BlockIdExt(-1, None, 100, b'\x11' * 32, b'\x22' * 32)
OTHER_BLOCK = BlockIdExt(-1, None, 101, b'\x33' * 32, b'\x44' * 32)
SESSION_ID = b'\x55' * 32
SLOT = 7


def tl_block(blk: BlockIdExt) -> bytes:
    return (blk.workchain.to_bytes(4, 'little', signed=True) + blk.shard.to_bytes(8, 'little', signed=True)
            + blk.seqno.to_bytes(4, 'little') + blk.root_hash + blk.file_hash)


def tag(name: str) -> bytes:
    return SCHEMAS.get_by_name(name).little_id()


def candidate_id(slot: int, hash_: bytes) -> bytes:
    return slot.to_bytes(4, 'little') + hash_


def ordinary_candidate(blk: BlockIdExt) -> bytes:
    parent = tag('consensus.candidateParent') + tag('consensus.candidateId') + candidate_id(SLOT - 1, b'\x66' * 32)
    return tag('consensus.candidateHashDataOrdinary') + tl_block(blk) + b'\x77' * 32 + parent


def first_candidate(blk: BlockIdExt) -> bytes:
    return (tag('consensus.candidateHashDataOrdinary') + tl_block(blk) + b'\x77' * 32
            + tag('consensus.candidateWithoutParents'))


def empty_candidate(blk: BlockIdExt) -> bytes:
    return tag('consensus.candidateHashDataEmpty') + tl_block(blk) + candidate_id(SLOT - 1, b'\x66' * 32)


def simplex_message(candidate: bytes, vote: str = 'consensus.simplex.finalizeVote') -> bytes:
    data = (tag(vote) + tag('consensus.candidateId')
            + candidate_id(SLOT, hashlib.sha256(candidate).digest()))
    return tag('consensus.dataToSign') + SESSION_ID + bytes([len(data)]) + data + b'\x00' * 3


def sign(message: bytes, keys: list) -> list:
    return [{'node_id_short': calculate_node_id_short(bytes(key.verify_key)).hex(),
             'signature': key.sign(message).signature} for key in keys]


def simplex_set(candidate: bytes, signatures: list, slot: int = SLOT) -> dict:
    # goes through TL as a real liteserver response does
    data = SCHEMAS.serialize('liteServer.signatureSet.simplex', {
        'cc_seqno': 1, 'validator_set_hash': 2, 'signatures': signatures,
        'session_id': SESSION_ID.hex(), 'slot': slot, 'candidate': candidate
    })
    return SCHEMAS.deserialize(data)[0]


def ordinary_set(signatures: list) -> dict:
    return {'@type': 'liteServer.signatureSet.ordinary', 'validator_set_hash': 2, 'catchain_seqno': 1,
            'signatures': signatures}


@pytest.mark.parametrize('make_candidate', [ordinary_candidate, first_candidate, empty_candidate])
def test_simplex(make_candidate):
    candidate = make_candidate(BLOCK)
    check_block_signatures(NODES, simplex_set(candidate, sign(simplex_message(candidate), KEYS[:3])), BLOCK)


def test_simplex_other_block():
    candidate = ordinary_candidate(OTHER_BLOCK)
    signature_set = simplex_set(candidate, sign(simplex_message(candidate), KEYS))
    with pytest.raises(ProofError, match='candidate block mismatch'):
        check_block_signatures(NODES, signature_set, BLOCK)


def test_simplex_other_slot():
    candidate = ordinary_candidate(BLOCK)
    signature_set = simplex_set(candidate, sign(simplex_message(candidate), KEYS), slot=SLOT + 1)
    with pytest.raises(ProofError, match='invalid signature'):
        check_block_signatures(NODES, signature_set, BLOCK)


def test_simplex_notarize_vote():
    candidate = ordinary_candidate(BLOCK)
    message = simplex_message(candidate, 'consensus.simplex.notarizeVote')
    with pytest.raises(ProofError, match='invalid signature'):
        check_block_signatures(NODES, simplex_set(candidate, sign(message, KEYS)), BLOCK)


@pytest.mark.parametrize('candidate', [b'', b'\x01\x02\x03\x04', tag('consensus.candidateId') + candidate_id(1, b'\x00' * 32)])
def test_simplex_invalid_candidate(candidate):
    signature_set = simplex_set(candidate, sign(simplex_message(candidate), KEYS))
    with pytest.raises(ProofError, match='invalid candidate'):
        check_block_signatures(NODES, signature_set, BLOCK)


def test_ordinary():
    signatures = sign(b'pn\x0b\xc5' + BLOCK.root_hash + BLOCK.file_hash, KEYS[:3])
    check_block_signatures(NODES, signatures, BLOCK)
    check_block_signatures(NODES, ordinary_set(signatures), BLOCK)
    with pytest.raises(ProofError, match='invalid signature'):
        check_block_signatures(NODES, ordinary_set(signatures), OTHER_BLOCK)


def test_unknown_signature_set():
    with pytest.raises(ProofError, match='unknown signature set'):
        check_block_signatures(NODES, {'@type': 'liteServer.signatureSet.other', 'signatures': []}, BLOCK)


def test_not_enough_weight():
    candidate = ordinary_candidate(BLOCK)
    signature_set = simplex_set(candidate, sign(simplex_message(candidate), KEYS[:2]))
    with pytest.raises(ProofError, match='has not been signed'):
        check_block_signatures(NODES, signature_set, BLOCK)


def test_duplicate_signature():
    candidate = ordinary_candidate(BLOCK)
    with pytest.raises(ProofError, match='duplicate node'):
        check_block_signatures(NODES, simplex_set(candidate, sign(simplex_message(candidate), KEYS[:1] * 3)), BLOCK)
    with pytest.raises(ProofError, match='duplicate node'):
        check_block_signatures(NODES, sign(b'pn\x0b\xc5' + BLOCK.root_hash + BLOCK.file_hash, KEYS[:1] * 3), BLOCK)
