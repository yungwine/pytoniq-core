import typing

from .tlb import TlbScheme, TlbError
from .. import Builder
from ..boc import Slice, Cell, CellTypes


class MerkleUpdate(TlbScheme):
    """
    !merkle_update#02 {X:Type} old_hash:bits256 new_hash:bits256 old:^X new:^X = MERKLE_UPDATE X;
    """

    def __init__(self, cell: Cell, old_hash: bytes, new_hash: bytes, old, new):
        self.cell = cell
        self.old_hash = old_hash
        self.new_hash = new_hash
        self.old = old
        self.new = new

    @classmethod
    def serialize(cls, *args): ...

    @classmethod
    def deserialize(cls, cell: Cell, deserializer: typing.Callable) -> typing.Optional["MerkleUpdate"]:
        if cell.type_ != CellTypes.merkle_update:
            return None

        cell_slice = cell.begin_parse()
        tag = cell_slice.load_bytes(1)[:1]
        # if tag != b'\x02':
        #     raise TlbError(f'MerkleUpdate deserialization error: unexpected tag {tag}')
        old_hash = cell_slice.load_bytes(32)
        new_hash = cell_slice.load_bytes(32)
        old = deserializer(cell_slice.load_ref().begin_parse())
        new = deserializer(cell_slice.load_ref().begin_parse())
        return cls(cell, old_hash, new_hash, old, new)


class CompactMerkleUpdate(TlbScheme):
    """
    compact_merkle_update#04 {X:Type} old_hash:bits256 new_hash:bits256 old_depth:uint16 new_depth:uint16
    old_compact:^Cell new:^(MERKLE_PROOF X) = CompactMerkleUpdate X;
    """

    def __init__(self, cell: Cell, old_hash: bytes, new_hash: bytes, old_depth: int, new_depth: int, old_compact: Cell, new):
        self.cell = cell
        self.old_hash = old_hash
        self.new_hash = new_hash
        self.old_depth = old_depth
        self.new_depth = new_depth
        self.old_compact = old_compact
        self.new = new

    @classmethod
    def serialize(cls, *args): ...

    @classmethod
    def deserialize(cls, cell: Cell, deserializer: typing.Optional[typing.Callable] = None) -> typing.Optional["CompactMerkleUpdate"]:
        if cell.type_ != CellTypes.ordinary:
            return None

        if len(cell.bits) != 8 + 256 + 256 + 16 + 16 or len(cell.refs) != 2:
            raise TlbError('CompactMerkleUpdate deserialization error: invalid cell size')
        cell_slice = cell.begin_parse()
        tag = cell_slice.load_bytes(1)
        if tag != b'\x04':
            raise TlbError(f'CompactMerkleUpdate deserialization error: unknown prefix tag: {tag}')
        old_hash = cell_slice.load_bytes(32)
        new_hash = cell_slice.load_bytes(32)
        old_depth = cell_slice.load_uint(16)
        new_depth = cell_slice.load_uint(16)
        old_compact = cell_slice.load_ref()
        proof = cell_slice.load_ref()

        new = None
        if proof.type_ == CellTypes.merkle_proof:
            new_root = proof[0]
            if proof.data[1:33] != new_hash or new_root.get_hash(0) != new_hash:
                raise TlbError('CompactMerkleUpdate deserialization error: new hash mismatch')
            if int.from_bytes(proof.data[33:35], 'big') != new_depth or new_root.get_depth(0) != new_depth:
                raise TlbError('CompactMerkleUpdate deserialization error: new depth mismatch')
            if deserializer is not None:
                new = deserializer(new_root.begin_parse())
        elif proof.type_ != CellTypes.pruned_branch:
            raise TlbError('CompactMerkleUpdate deserialization error: new state is not a merkle proof')

        return cls(cell, old_hash, new_hash, old_depth, new_depth, old_compact, new)


def deserialize_state_update(cell: Cell, deserializer: typing.Callable) -> typing.Union[MerkleUpdate, CompactMerkleUpdate, None]:
    if cell.type_ == CellTypes.ordinary:
        return CompactMerkleUpdate.deserialize(cell, deserializer)
    return MerkleUpdate.deserialize(cell, deserializer)


class HashUpdate(TlbScheme):
    """
    update_hashes#72 {X:Type} old_hash:bits256 new_hash:bits256 = HASH_UPDATE X;
    """

    def __init__(self, old_hash: bytes, new_hash: bytes):
        self.old_hash = old_hash
        self.new_hash = new_hash

    def serialize(self):
        return Builder()\
                .store_bytes(b'\x72')\
                .store_bytes(self.old_hash)\
                .store_bytes(self.new_hash)\
                .end_cell()

    @classmethod
    def deserialize(cls, cell_slice: Slice):
        if cell_slice.is_special():
            return None
        tag = cell_slice.load_bytes(1)[:1]
        if tag != b'r':
            raise TlbError(f'HashUpdate deserialization error: unexpected tag {tag}')
        old_hash = cell_slice.load_bytes(32)
        new_hash = cell_slice.load_bytes(32)
        return cls(old_hash, new_hash)


def deserialize_shard_hashes(cell_slice: Slice):
    from .block import BinTree, ShardDescr
    shard_hashes = cell_slice.load_dict(32, value_deserializer=lambda src: BinTree.deserialize(
        src.load_ref().begin_parse()))
    if shard_hashes:
        for k in shard_hashes:
            for i in range(len(shard_hashes[k].list)):
                if not shard_hashes[k].list[i].is_special():
                    shard_hashes[k].list[i] = ShardDescr.deserialize(shard_hashes[k].list[i])
                else:
                    shard_hashes[k].list[i] = None
    return shard_hashes


def uint64_to_int64(num: int):
    return (num & ((1 << 63) - 1)) - (num & (1 << 63))
