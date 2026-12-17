import hashlib
import json
import uuid

from app.sync.signatures import DeviceSigningKey, canonical_json


COLLECTIONS = ("categories", "functions", "songs", "programs")
MAX_BATCH_BYTES = 1024 * 1024
MAX_COLLECTION_ITEMS = 100000
MAX_TOTAL_ITEMS = 100000
MAX_TRANSFER_BYTES = 64 * 1024 * 1024


def _wire_size(message):
    return len(json.dumps(message).encode("utf-8"))


def _signed_envelope(identity, message):
    return {
        "message": message,
        "signature": identity.sign(message),
    }


def _read_signed_envelope(transport, sock, public_key, max_batch_bytes):
    envelope = transport.recv_msg(sock)
    if not isinstance(envelope, dict):
        raise ValueError("Le lot de synchronisation reçu est invalide.")
    if set(envelope) != {"message", "signature"}:
        raise ValueError("L'enveloppe du lot de synchronisation est invalide.")
    message = envelope["message"]
    signature = envelope["signature"]
    if not isinstance(message, dict) or not isinstance(signature, str):
        raise ValueError("La signature du lot de synchronisation est invalide.")
    if _wire_size(envelope) > max_batch_bytes:
        raise ValueError("Le lot reçu dépasse la taille maximale autorisée.")
    if not DeviceSigningKey.verify(public_key, message, signature):
        raise ValueError("La signature d'un lot de synchronisation est invalide.")
    return message


def _make_batch(transfer_id, direction, collection, sequence, items):
    return {
        "type": "SYNC_BATCH",
        "version": 1,
        "transfer_id": transfer_id,
        "direction": direction,
        "collection": collection,
        "sequence": sequence,
        "items": items,
        "sha256": hashlib.sha256(canonical_json(items)).hexdigest(),
    }


def _encoded_size(identity, message):
    return _wire_size(_signed_envelope(identity, message))


def _estimated_envelope_size(message):
    return _wire_size({"message": message, "signature": "A" * 88})


def send_exchange(
    transport, sock, data, direction, identity,
    max_batch_bytes=MAX_BATCH_BYTES
):
    if direction not in ("pull", "push"):
        raise ValueError("La direction de synchronisation est invalide.")
    if not isinstance(data, dict) or set(data) != set(COLLECTIONS):
        raise ValueError("Les collections de synchronisation sont invalides.")
    if not all(
        isinstance(data[name], list)
        and all(isinstance(item, dict) for item in data[name])
        and len(data[name]) <= MAX_COLLECTION_ITEMS
        for name in COLLECTIONS
    ):
        raise ValueError("Les éléments de synchronisation sont invalides.")
    if sum(len(data[name]) for name in COLLECTIONS) > MAX_TOTAL_ITEMS:
        raise ValueError("Le transfert contient trop d'éléments.")

    transfer_id = str(uuid.uuid4())
    counts = {name: len(data[name]) for name in COLLECTIONS}
    for collection in COLLECTIONS:
        for item in data[collection]:
            single_item = _make_batch(
                transfer_id, direction, collection, MAX_TOTAL_ITEMS, [item]
            )
            if _estimated_envelope_size(single_item) > max_batch_bytes:
                raise ValueError(
                    f"Un élément de la collection {collection} dépasse "
                    "la taille maximale d'un lot."
                )
    start = {
        "type": "SYNC_BATCH_START",
        "version": 1,
        "transfer_id": transfer_id,
        "direction": direction,
        "counts": counts,
    }
    if _encoded_size(identity, start) > max_batch_bytes:
        raise ValueError("L'en-tête du transfert dépasse la taille maximale.")
    transport.send_msg(sock, _signed_envelope(identity, start))

    sequence = 0
    for collection in COLLECTIONS:
        items = []
        for item in data[collection]:
            candidate = items + [item]
            message = _make_batch(
                transfer_id, direction, collection, sequence, candidate
            )
            if _encoded_size(identity, message) > max_batch_bytes:
                if not items:
                    raise ValueError(
                        f"Un élément de la collection {collection} dépasse "
                        "la taille maximale d'un lot."
                    )
                message = _make_batch(
                    transfer_id, direction, collection, sequence, items
                )
                transport.send_msg(sock, _signed_envelope(identity, message))
                sequence += 1
                items = [item]
                message = _make_batch(
                    transfer_id, direction, collection, sequence, items
                )
                if _encoded_size(identity, message) > max_batch_bytes:
                    raise ValueError(
                        f"Un élément de la collection {collection} dépasse "
                        "la taille maximale d'un lot."
                    )
            else:
                items = candidate
        if items:
            message = _make_batch(
                transfer_id, direction, collection, sequence, items
            )
            transport.send_msg(sock, _signed_envelope(identity, message))
            sequence += 1

    end = {
        "type": "SYNC_BATCH_END",
        "version": 1,
        "transfer_id": transfer_id,
        "direction": direction,
        "counts": counts,
        "batch_count": sequence,
    }
    if _encoded_size(identity, end) > max_batch_bytes:
        raise ValueError("La clôture du transfert dépasse la taille maximale.")
    transport.send_msg(sock, _signed_envelope(identity, end))


def receive_exchange(
    transport, sock, direction, public_key,
    max_batch_bytes=MAX_BATCH_BYTES
):
    start = _read_signed_envelope(
        transport, sock, public_key, max_batch_bytes
    )
    if (
        start.get("type") != "SYNC_BATCH_START"
        or start.get("version") != 1
        or start.get("direction") != direction
        or not isinstance(start.get("transfer_id"), str)
    ):
        raise ValueError("L'en-tête du transfert de synchronisation est invalide.")
    transfer_id = start["transfer_id"]
    counts = start.get("counts")
    if not isinstance(counts, dict) or set(counts) != set(COLLECTIONS):
        raise ValueError("Le nombre d'éléments du transfert est invalide.")
    if any(
        type(counts[name]) is not int
        or counts[name] < 0
        or counts[name] > MAX_COLLECTION_ITEMS
        for name in COLLECTIONS
    ):
        raise ValueError("Le nombre d'éléments du transfert est hors limites.")
    if sum(counts.values()) > MAX_TOTAL_ITEMS:
        raise ValueError("Le transfert contient trop d'éléments.")

    result = {name: [] for name in COLLECTIONS}
    sequence = 0
    collection_index = 0
    total_bytes = 0
    while True:
        message = _read_signed_envelope(
            transport, sock, public_key, max_batch_bytes
        )
        if message.get("transfer_id") != transfer_id:
            raise ValueError("Le lot appartient à un autre transfert.")
        if (
            message.get("version") != 1
            or message.get("direction") != direction
        ):
            raise ValueError("La version ou la direction du lot est invalide.")

        if message.get("type") == "SYNC_BATCH_END":
            if (
                message.get("counts") != counts
                or type(message.get("batch_count")) is not int
                or message.get("batch_count") != sequence
                or sum(len(items) for items in result.values())
                != sum(counts.values())
            ):
                raise ValueError("Le transfert de synchronisation est incomplet.")
            if any(len(result[name]) != counts[name] for name in COLLECTIONS):
                raise ValueError("Le transfert contient un nombre d'éléments incorrect.")
            return result

        if message.get("type") != "SYNC_BATCH":
            raise ValueError("Le type de lot de synchronisation est inconnu.")
        if message.get("sequence") != sequence:
            raise ValueError("L'ordre des lots de synchronisation est invalide.")
        collection = message.get("collection")
        if collection not in COLLECTIONS:
            raise ValueError("La collection du lot est invalide.")
        next_index = COLLECTIONS.index(collection)
        if next_index < collection_index:
            raise ValueError("Les collections du transfert sont désordonnées.")
        for skipped in COLLECTIONS[collection_index:next_index]:
            if len(result[skipped]) != counts[skipped]:
                raise ValueError("Une collection du transfert est incomplète.")
        collection_index = next_index

        items = message.get("items")
        if (
            not isinstance(items, list)
            or not items
            or not all(isinstance(item, dict) for item in items)
            or hashlib.sha256(canonical_json(items)).hexdigest()
            != message.get("sha256")
        ):
            raise ValueError("Le contenu ou l'empreinte du lot est invalide.")
        total_bytes += len(canonical_json(items))
        if total_bytes > MAX_TRANSFER_BYTES:
            raise ValueError("Le transfert dépasse la taille maximale autorisée.")
        if len(result[collection]) + len(items) > counts[collection]:
            raise ValueError("Le lot dépasse le nombre d'éléments annoncé.")
        result[collection].extend(items)
        sequence += 1
