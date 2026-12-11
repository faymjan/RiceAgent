from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from sqlalchemy import inspect

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.db.models import Farm, Organization, User, UserFarmAssignment
from app.db.session import get_engine, get_session_factory, init_db
from app.services.session_auth_service import hash_password


ACCOUNT_SPECS = (
    {"id": "user_riceadmin", "username": "riceadmin", "display_name": "Rice 超级管理员", "role": "platform_admin"},
    {"id": "user_farm", "username": "farm", "display_name": "农场管理员", "role": "farm_admin"},
    {"id": "user_fuser", "username": "fuser", "display_name": "普通用户", "role": "user"},
)
ORG_ID = "org_local_demo"
FARM_ID = "farm_local_demo"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Provision the three documented local Rice Agent login accounts.")
    parser.add_argument(
        "--confirm-weak-demo-password",
        action="store_true",
        help="Required acknowledgement that the documented 123456 password is local-development only.",
    )
    return parser.parse_args()


def _password(args: argparse.Namespace) -> str:
    password = os.environ.get("RICE_AGENT_DEV_ACCOUNT_PASSWORD") or getpass.getpass("Local account password: ")
    if password == "123456" and not args.confirm_weak_demo_password:
        raise SystemExit("Refusing weak demo password without --confirm-weak-demo-password")
    if not password:
        raise SystemExit("A non-empty local account password is required")
    return password


def _guard_target() -> None:
    if settings.rice_agent_environment != "development":
        raise SystemExit("Local account provisioning is restricted to RICE_AGENT_ENVIRONMENT=development")
    engine = get_engine()
    if engine.dialect.name == "postgresql" and engine.url.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Refusing to provision documented weak demo accounts outside a local PostgreSQL target")
    if engine.dialect.name == "sqlite":
        init_db(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "password_hash" not in columns:
        raise SystemExit("users.password_hash is missing; apply migration 0012_user_password_hash first")


def _ensure_user(db, spec: dict[str, str], password: str) -> User:
    by_id = db.get(User, spec["id"])
    by_name = db.query(User).filter(User.username == spec["username"]).one_or_none()
    if by_id is not None and by_id.username != spec["username"]:
        raise RuntimeError(f"User id {spec['id']} already belongs to another username")
    if by_name is not None and by_name.id != spec["id"]:
        raise RuntimeError(f"Username {spec['username']} already belongs to another user id")
    user = by_id or by_name
    if user is None:
        user = User(id=spec["id"], org_id=ORG_ID, username=spec["username"])
        db.add(user)
    elif user.org_id != ORG_ID:
        raise RuntimeError(f"User {spec['username']} belongs to another organization")
    user.display_name = spec["display_name"]
    user.role = spec["role"]
    user.password_hash = hash_password(password)
    return user


def provision(password: str) -> dict[str, object]:
    _guard_target()
    engine = get_engine()
    with get_session_factory()() as db:
        organization = db.get(Organization, ORG_ID)
        if organization is None:
            organization = Organization(id=ORG_ID, name="Rice Agent 本地演示组织")
            db.add(organization)

        farm = db.get(Farm, FARM_ID)
        if farm is None:
            farm = Farm(id=FARM_ID, org_id=ORG_ID, name="Rice Agent 本地演示农场", created_by="user_riceadmin")
            db.add(farm)
        elif farm.org_id != ORG_ID:
            raise RuntimeError(f"Farm {FARM_ID} belongs to another organization")

        users = [_ensure_user(db, spec, password) for spec in ACCOUNT_SPECS]
        db.flush()
        for user, assignment_role in ((users[1], "manager"), (users[2], "viewer")):
            assignment_id = f"assignment_{user.username}_{FARM_ID}"
            assignment = db.get(UserFarmAssignment, assignment_id)
            if assignment is None:
                assignment = UserFarmAssignment(
                    assignment_id=assignment_id,
                    org_id=ORG_ID,
                    user_id=user.id,
                    farm_id=FARM_ID,
                    role_on_farm=assignment_role,
                    is_active=True,
                )
                db.add(assignment)
            else:
                if assignment.org_id != ORG_ID or assignment.user_id != user.id or assignment.farm_id != FARM_ID:
                    raise RuntimeError(f"Assignment id collision: {assignment_id}")
                assignment.role_on_farm = assignment_role
                assignment.is_active = True
        db.commit()

    return {
        "status": "PROVISIONED",
        "databaseDialect": engine.dialect.name,
        "organizationId": ORG_ID,
        "farmId": FARM_ID,
        "accounts": [{"username": spec["username"], "userId": spec["id"], "role": spec["role"]} for spec in ACCOUNT_SPECS],
        "plaintextPasswordPersisted": False,
    }


if __name__ == "__main__":
    arguments = parse_args()
    print(json.dumps(provision(_password(arguments)), ensure_ascii=False, indent=2))
