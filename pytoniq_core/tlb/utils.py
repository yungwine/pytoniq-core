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

    Used in blocks instead of MERKLE_UPDATE when global version of the network (config param 8) is 19 or higher.
    It is an ordinary cell. There is no old state in it, only old_compact: a bitmap of the old state cells needed to apply the update.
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
    def deserialize(cls, cell: Cell, deserializer: typing.Callable) -> typing.Optional["CompactMerkleUpdate"]:
        if cell.type_ != CellTypes.ordinary:
            return None

        cell_slice = cell.begin_parse()
        tag = cell_slice.load_bytes(1)
        if tag != b'\x04':
            raise TlbError(f'CompactMerkleUpdate deserialization error: unexpected tag {tag}')
        old_hash = cell_slice.load_bytes(32)
        new_hash = cell_slice.load_bytes(32)
        old_depth = cell_slice.load_uint(16)
        new_depth = cell_slice.load_uint(16)
        old_compact = cell_slice.load_ref()
        new_proof = cell_slice.load_ref()
        if new_proof.type_ == CellTypes.merkle_proof:
            new = deserializer(new_proof[0].begin_parse())
        elif new_proof.type_ == CellTypes.pruned_branch:
            new = None
        else:
            raise TlbError(f'CompactMerkleUpdate deserialization error: unexpected type of new: {new_proof.type_}')
        return cls(cell, old_hash, new_hash, old_depth, new_depth, old_compact, new)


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
