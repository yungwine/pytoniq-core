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


@pytest.mark.parametrize('make_candidate', [ordinary_candidate, first_candidate, empty_candidate])
def test_simplex_raw_candidate(make_candidate):
    candidate = make_candidate(BLOCK)
    signature_set = simplex_set(candidate, sign(simplex_message(candidate), KEYS[:3]))
    signature_set['candidate'] = candidate
    check_block_signatures(NODES, signature_set, BLOCK)
    with pytest.raises(ProofError, match='candidate block mismatch'):
        check_block_signatures(NODES, signature_set, OTHER_BLOCK)

    signature_set['candidate'] = candidate + b'\x00' * 4
    with pytest.raises(ProofError, match='invalid candidate'):
        check_block_signatures(NODES, signature_set, BLOCK)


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


@pytest.mark.parametrize('candidate', [
    b'',
    b'\x01\x02\x03\x04',
    tag('consensus.candidateId') + candidate_id(1, b'\x00' * 32),
    tag('consensus.simplex.voteSignatureSet') + b'\xff' * 4,  # vector longer than the data
])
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


def test_exactly_two_thirds():
    candidate = ordinary_candidate(BLOCK)
    signature_set = simplex_set(candidate, sign(simplex_message(candidate), KEYS[:2]))
    with pytest.raises(ProofError, match='has not been signed'):
        check_block_signatures(NODES[:3], signature_set, BLOCK)


def test_no_validators():
    with pytest.raises(ProofError, match='has not been signed'):
        check_block_signatures([], simplex_set(ordinary_candidate(BLOCK), []), BLOCK)


def test_duplicate_signature():
    candidate = ordinary_candidate(BLOCK)
    with pytest.raises(ProofError, match='duplicate node'):
        check_block_signatures(NODES, simplex_set(candidate, sign(simplex_message(candidate), KEYS[:1] * 3)), BLOCK)
    with pytest.raises(ProofError, match='duplicate node'):
        check_block_signatures(NODES, sign(b'pn\x0b\xc5' + BLOCK.root_hash + BLOCK.file_hash, KEYS[:1] * 3), BLOCK)


def test_simplex_testnet_block():
    blk = BlockIdExt(-1, None, 107656191, '2ca1eba7af9c0e9b0a18a453e4f2a6fbee1e53ec0267f336aecf6d15ea4cc9be', '0587f57c19c0a97b324a0464ebf26cf01586ca426be563806b2330ab2a741298')
    validators = {
        '1bb2d518d8b7e713ee6b19d3886cc1cde6759487e9d8edbf7b17de745e37aa28': 82351559572363233,
        '648ed2894a0de9b9e008bd7ccfc1a9f445aed2899f9c4c77f975267e12ff61d0': 82351559572363233,
        '542d115c82239dcac83e2caad58d63ebd5fbd833ba1719bbbaaef7e2277e6351': 82351532121843375,
        'aed39ddcd66afef0f3202e0992573cfcfc5089d2c177c4b15b839fc672a317a8': 82351532121843375,
        '32241e53e94aa3d4a16024b749fb7928b095c7b91f83a11cb75128696702401d': 82351532121843375,
        '07bd22c1d0d696835abc9dd4482eec6c13ffeb19eb49e5aa84c59620e618ae7f': 82351532121843375,
        '039b4964c2eb81764f6145af520eb2504fb9ee58e3ca3edae41a6f870fc0b200': 82351532121843375,
        'cad6277df109c663882da8568696970cdc2e0c11ad6e42946a16444c7cb9e470': 82351532121843375,
        '2b0bc138bdff89949691c6b9b66a5eddda51edd9535fd01e0ea32bb4a586a0f1': 82351532121843375,
        'b1cc0b6135de6b8b9f4c7ef1593a895d582c7cb4acc042c4145adf82fcfa54cb': 82351532121843375,
        '2823f800eac70fca38eb2e97091ea058848a57dff9c148bc9b625d4c728a1b90': 82351532121843375,
        '324e33fd8e86602baa33ba536cdb304d0598d1bf9a828a270bfbaea4d8a1bf77': 82351532121843375,
        'abe59ba69d9f3625f15d3a4a27fd238496e1af92a31833ed0feed710be41fe71': 82351532121843375,
        '7a5a11b9ef3b26ba5e191976874fd5aef5aa72eddcdad9960a5e99a05addd0f8': 82351532121843375,
    }
    signature_set = SCHEMAS.deserialize(bytes.fromhex('009824ac9c8309002d5799310a000000b23dcb72598b860222249a0aee4b9a811a3f403d56cd5b4141858d6643268d3440c8e2afc08af52d4a5ce357864409355df4233f07db54512980c8a383182f609255986a351a6e0191e83fa793973ef3ab8d96a36af14ef67febe8440878a4e30a0000001728113bf5a55784d380bf1f4d504d5c428d5a8868e3e45102ccc1b2ab07cd3440f526a35226b40f7f22ee8c6d9fe4f8cc231e6d98f02706e982944e8520e252d67cace1581ed2207d4dfe7f5b753e5ab43eb09221f3eacef4e61d42b75674040e0000004d008fc9a6d6e77a1025801d9383b1dfe66044cbe18b375e50a233a4a8fe391340c0faa96a2f9207e5adb6c5ad3c267748ff6a8366e58baba21897fcd598f31e8ad87024355ae1ce0d3c87c2e00ef122b9c3d9f93b37cb33f5e94fc3930dc3d102000000c51510667130eff988cd18a540586c0a9ca65ae2e63e0d714680f0e78d187c724094128ffde92fa40c6a5645c4ea537ba51cd0d9956323bbb80dee42b698a931fd60a5755ff8cf5fed64db5832d040af8ee964b0c90276ead959403761db9e910a0000007eb1e1c77800a8ecf567d7744316f6bbe591f7eedba78306da455b3c78f136c74081d5e0bc1f0e581a0d342c5d0e292f2a23c23a8bf1e96528947f81aab169ca7e8fbe16c5da3876c894ccf510c5800e2adef903f7f67b5b69a4529781c280450e000000df66c938607249327f7e78e717d96df7aedf5c7309c1875c4d128ab212494e29409d075c4d21a3eb8b4f4c03a248f9d23611d1301e695a830f428673198f80c0082617db33f70e15de10e0da0527d7492fe8e60de419efb702bc37e6f68a74020e000000546ca2c4aa781af4e272f68015babcac927cda8d0240da3658aac7fdaf5e91b640bed12264dc6f2ab9bfe4c4a050b7bd26eff75282d016a3b97ab5a1aab494a22a7d51f564b2dc8d8c7e4c1cac2f64c2283e5b22bffcb1e33cd0981b65d6db2a0f00000077096375bf9724ee5d98a11ad7f5058ffe4c000cd347f51bf4405ab6f025759b408d072eb7165a6bb4622591f9de754a11d7d1dd0721a3ef33831e9cdd77ae3625270bdc5e8f6af9d5db9f714564d1429cb808cfe13ce0cc182a3a2b7d89c9ae0a0000006ee2a672b6854c16e449c534698b2f02d7460e99beb01ba69804d964815bbd6e40b3a68dfe0c386e136d60031b41f663a65f64ab9b67e0ff2bd06608c17e2b937acfdefa62f097f9c84df98807ea66877dd4bdc70b21fd52fb4eac7413832699010000004e70b787608faff9221af3c3736419f2de24c9adf62915572dcd09386d9223b4404cfc7d780c7720a1cfff8679ae38f28746fce1f20fb5eb07ae8178c2be9848a56933dfe16179cf009e86b6e6d67775f3c1aee7542643afeacef0ec182b8e02060000003df5edd5f4eb941e3f84c2de10ed541219e6be73c906668e3a76911f38dfa86767010000a0dcbcf9e8ffffffff0000000000000080ffb36a062ca1eba7af9c0e9b0a18a453e4f2a6fbee1e53ec0267f336aecf6d15ea4cc9be0587f57c19c0a97b324a0464ebf26cf01586ca426be563806b2330ab2a741298dc4c6c89a8d4b8aa2a9df2cd5621b796b71d248410a891738c7510ab1a215594f19a4b1a3fcd91b666010000aa20645e69b44280c188f677b8e0d685699cd2e88710fcf67019b15d694cc4b2000000'))[0]
    nodes = [ValidatorDescr('validator', SigPubKey(bytes.fromhex(key)), weight) for key, weight in validators.items()]

    check_block_signatures(nodes, signature_set, blk)

    signature_set['signatures'].pop()
    with pytest.raises(ProofError, match='has not been signed'):
        check_block_signatures(nodes, signature_set, blk)
