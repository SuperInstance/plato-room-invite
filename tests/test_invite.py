"""Tests for plato-room-invite — token creation, claiming, expiry and revocation."""
import time

import pytest

from plato_room_invite import InviteStatus, RoomInvite, RoomInviteSystem


@pytest.fixture
def system():
    return RoomInviteSystem()


def test_create_invite(system):
    invite = system.create("room1", created_by="admin", role="member")
    assert isinstance(invite, RoomInvite)
    assert invite.token
    assert invite.room == "room1"
    assert invite.role == "member"
    assert invite.status is InviteStatus.PENDING
    assert invite.max_uses == 1


def test_tokens_are_unique(system):
    tokens = {system.create("room1").token for _ in range(5)}
    assert len(tokens) == 5


def test_claim_marks_invite_claimed(system):
    invite = system.create("room1")
    claimed = system.claim(invite.token, "agent1")
    assert claimed is not None
    assert claimed.uses == 1
    assert claimed.status is InviteStatus.CLAIMED
    assert claimed.claimed_by == ["agent1"]


def test_claim_beyond_max_uses_fails(system):
    invite = system.create("room1", max_uses=1)
    assert system.claim(invite.token, "agent1") is not None
    assert system.claim(invite.token, "agent2") is None


def test_claim_unknown_token(system):
    assert system.claim("nope", "agent1") is None


def test_revoke_blocks_claim(system):
    invite = system.create("room1")
    assert system.revoke(invite.token) is True
    assert system.claim(invite.token, "agent1") is None
    assert system.get(invite.token).status is InviteStatus.REVOKED


def test_revoke_of_claimed_invite_fails(system):
    invite = system.create("room1")
    system.claim(invite.token, "agent1")
    assert system.revoke(invite.token) is False


def test_expired_invite_cannot_be_claimed(system):
    invite = system.create("room1")
    invite.expires_at = time.time() - 1
    assert system.claim(invite.token, "agent1") is None
    assert system.get(invite.token).status is InviteStatus.EXPIRED


def test_purge_expired(system):
    invite = system.create("room1")
    invite.expires_at = time.time() - 1
    assert system.purge_expired() == 1
    assert system.get(invite.token).status is InviteStatus.EXPIRED


def test_revoke_all_in_room(system):
    system.create("room1", created_by="admin")
    system.create("room1", created_by="admin")
    system.create("room2", created_by="admin")
    assert system.revoke_all("room1") == 2
    assert system.get(system.room_invites("room2")[0].token).status is InviteStatus.PENDING


def test_revoke_all_filters_by_creator(system):
    system.create("room1", created_by="admin")
    system.create("room1", created_by="other")
    assert system.revoke_all("room1", created_by="admin") == 1


def test_room_and_agent_listings(system):
    system.create("room1", created_by="admin")
    system.create("room2", created_by="admin")
    assert len(system.room_invites("room1")) == 1
    assert len(system.agent_invites("admin")) == 2


def test_create_batch(system):
    invites = system.create_batch("room1", 3, created_by="admin")
    assert len(invites) == 3
    assert len({i.token for i in invites}) == 3


def test_claim_history(system):
    invite = system.create("room1")
    system.claim(invite.token, "agent1")
    history = system.claim_history(room="room1")
    assert len(history) == 1
    assert history[0]["agent"] == "agent1"
    assert system.claim_history(room="other_room") == []


def test_max_invites_per_room_revokes_oldest():
    system = RoomInviteSystem(max_invites_per_room=2)
    first = system.create("room1")
    system.create("room1")
    system.create("room1")
    assert system.get(first.token).status is InviteStatus.REVOKED


def test_stats(system):
    system.create("room1")
    invite = system.create("room1")
    system.claim(invite.token, "agent1")
    stats = system.stats
    assert stats["total"] == 2
    assert stats["pending"] == 1
    assert stats["claimed"] == 1
    assert stats["claims"] == 1
