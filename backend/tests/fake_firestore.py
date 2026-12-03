import copy
from typing import Any, Dict, List, Optional
import uuid


class FakeSnapshot:
    def __init__(self, doc_id: str, data: Optional[Dict[str, Any]], ref: "FakeDocRef") -> None:
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.reference = ref

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self._data) if self._data is not None else None


class FakeDocRef:
    def __init__(self, store: Dict[str, Any], path: tuple[str, ...]) -> None:
        self._store = store
        self._path = path
        self.id = path[-1]

    def _parent_dict(self) -> Dict[str, Any]:
        node = self._store
        for part in self._path[:-1]:
            node = node.setdefault(part, {})
        return node

    def get(self) -> FakeSnapshot:
        parent = self._parent_dict()
        entry = parent.get(self.id)
        data = entry.get("__data__") if isinstance(entry, dict) else None
        return FakeSnapshot(self.id, data, self)

    def set(self, data: Dict[str, Any], merge: bool = False) -> None:
        parent = self._parent_dict()
        entry = parent.setdefault(self.id, {"__data__": None, "__sub__": {}})
        if merge and isinstance(entry.get("__data__"), dict):
            entry["__data__"].update(copy.deepcopy(data))
        else:
            entry["__data__"] = copy.deepcopy(data)

    def delete(self) -> None:
        parent = self._parent_dict()
        parent.pop(self.id, None)

    def collection(self, name: str) -> "FakeCollectionRef":
        parent = self._parent_dict()
        entry = parent.setdefault(self.id, {"__data__": None, "__sub__": {}})
        return FakeCollectionRef(self._store, self._path + ("__sub__", name))


class FakeCollectionRef:
    def __init__(self, store: Dict[str, Any], path: tuple[str, ...]) -> None:
        self._store = store
        self._path = path
        self._limit: Optional[int] = None

    def _col_dict(self) -> Dict[str, Any]:
        node = self._store
        for part in self._path:
            node = node.setdefault(part, {})
        return node

    def document(self, doc_id: Optional[str] = None) -> FakeDocRef:
        did = doc_id or uuid.uuid4().hex[:16]
        return FakeDocRef(self._store, self._path + (did,))

    def limit(self, count: int) -> "FakeCollectionRef":
        clone = FakeCollectionRef(self._store, self._path)
        clone._limit = count
        return clone

    def stream(self) -> List[FakeSnapshot]:
        col = self._col_dict()
        snaps: List[FakeSnapshot] = []
        for doc_id, entry in list(col.items()):
            if isinstance(entry, dict) and entry.get("__data__") is not None:
                snaps.append(
                    FakeSnapshot(doc_id, entry["__data__"], FakeDocRef(self._store, self._path + (doc_id,)))
                )
        if self._limit is not None:
            return snaps[: self._limit]
        return snaps


class FakeBatch:
    def __init__(self) -> None:
        self._ops: list = []

    def set(self, ref: FakeDocRef, data: Dict[str, Any], merge: bool = False) -> None:
        self._ops.append(("set", ref, data, merge))

    def delete(self, ref: FakeDocRef) -> None:
        self._ops.append(("delete", ref))

    def commit(self) -> None:
        for op in self._ops:
            if op[0] == "set":
                _, ref, data, merge = op
                ref.set(data, merge=merge)
            elif op[0] == "delete":
                _, ref = op
                ref.delete()
        self._ops.clear()


class FakeFirestoreClient:
    def __init__(self) -> None:
        self._store: Dict[str, Any] = {}

    def collection(self, name: str) -> FakeCollectionRef:
        return FakeCollectionRef(self._store, (name,))

    def batch(self) -> FakeBatch:
        return FakeBatch()
