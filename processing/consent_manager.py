from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

CONSENT_DIR = (
    BASE_DIR
    / "data"
    / "participants"
)

CONSENT_FILE = (
    CONSENT_DIR
    / "consent_log.csv"
)

# Debe coincidir con "Versión del aviso" en privacy/privacy_notice.txt.
# Al cambiarla, la app pide aceptar de nuevo el aviso actualizado.
NOTICE_VERSION = "1.1"

FIELDNAMES = [
    "participant_id",
    "notice_version",
    "accepted",
    "timestamp",
]


def load_consents() -> list[dict]:

    if not CONSENT_FILE.exists():
        return []

    with open(
        CONSENT_FILE,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:

        return list(
            csv.DictReader(f)
        )


def has_valid_consent(
    participant_id: str,
    notice_version: str = NOTICE_VERSION
) -> bool:

    participant_id = (
        participant_id
        .strip()
        .upper()
    )

    for row in load_consents():

        row_participant = (
            row.get(
                "participant_id",
                ""
            )
            .strip()
            .upper()
        )

        row_version = (
            row.get(
                "notice_version",
                ""
            )
            .strip()
        )

        row_accepted = (
            row.get(
                "accepted",
                ""
            )
            .strip()
            .lower()
        )

        if (
            row_participant == participant_id
            and row_version == notice_version
            and row_accepted == "true"
        ):
            return True

    return False


def register_consent(
    participant_id: str,
    accepted: bool
) -> bool:

    CONSENT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    participant_id = (
        participant_id
        .strip()
        .upper()
    )

    # Si ya aceptó esta misma versión,
    # no generamos otra fila.
    if (
        accepted
        and has_valid_consent(
            participant_id,
            NOTICE_VERSION
        )
    ):
        return False

    file_exists = CONSENT_FILE.exists()

    with open(
        CONSENT_FILE,
        "a",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=FIELDNAMES
        )

        if not file_exists:
            writer.writeheader()

        writer.writerow({
            "participant_id": participant_id,
            "notice_version": NOTICE_VERSION,
            "accepted": bool(accepted),
            "timestamp": datetime.now().isoformat(
                timespec="seconds"
            ),
        })

    return True

def latest_consent(participant_id: str) -> dict | None:
    """
    Último consentimiento aceptado por el participante (versión y
    fecha). Se envía al servidor con cada sesión para que la
    investigadora tenga constancia también en participación remota.
    """

    participant_id = participant_id.strip().upper()

    accepted = [
        row
        for row in load_consents()
        if row.get("participant_id", "").strip().upper() == participant_id
        and row.get("accepted", "").strip().lower() == "true"
    ]

    if not accepted:
        return None

    last = accepted[-1]

    return {
        "notice_version": last.get("notice_version", ""),
        "timestamp": last.get("timestamp", ""),
    }
