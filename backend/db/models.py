from sqlalchemy import Column, String, Text, DateTime, Integer, ForeignKey, Boolean, JSON
from sqlalchemy.sql import func
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.dialects.postgresql import UUID
from pgvector.sqlalchemy import Vector
from datetime import datetime
import uuid

class Base(DeclarativeBase):
    pass

class Agent(Base):
    __tablename__ = "agents"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    role = Column(String(100), nullable=False)
    goal = Column(Text, nullable=False)
    system_prompt = Column(Text, nullable=False)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    memory_namespace = Column(String, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    metadata_ = Column("metadata", JSON, default=dict)

    parent   = relationship("Agent", foreign_keys=[parent_id], remote_side="Agent.id", back_populates="children")
    children = relationship("Agent", foreign_keys=[parent_id], back_populates="parent")
    spawn_events = relationship("SpawnEvent", foreign_keys="SpawnEvent.child_agent_id", back_populates="child")
    deployed_apps = relationship("DeployedApp", back_populates="agent")

class Memory(Base):
    __tablename__ = "memories"
    id = Column(Integer, primary_key=True)
    agent_id = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(768), nullable=True)
    memory_type = Column(String(50), default="conversation")
    created_at = Column(DateTime, default=datetime.utcnow)

class SpawnEvent(Base):
    __tablename__ = "spawn_events"
    id = Column(Integer, primary_key=True)
    parent_agent_id = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True)
    child_agent_id  = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    reason = Column(Text)
    spawned_at = Column(DateTime, default=datetime.utcnow)
    child = relationship("Agent", foreign_keys=[child_agent_id], back_populates="spawn_events")


class DeployedApp(Base):
    """Tracks every app an agent has deployed to Cloud Run."""
    __tablename__ = "deployed_apps"

    id          = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id    = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    app_name    = Column(String(64), nullable=False, unique=True)
    description = Column(Text, default="")
    language    = Column(String(16), default="python")
    url         = Column(String(256), nullable=False)
    image       = Column(String(256), nullable=False)
    status      = Column(String(32), default="active")  # active | deleted | failed
    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    deleted_at  = Column(DateTime(timezone=True), nullable=True)

    source_code = Column(Text, nullable=True)

    # Relationship back to the agent that built this app
    agent = relationship("Agent", back_populates="deployed_apps")


class HealingEvent(Base):
    __tablename__ = "healing_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    app_name = Column(String(64), nullable=False)
    error_type = Column(String(32), nullable=False)
    error_detail = Column(Text)
    status = Column(String(32), default="detected")
    repair_attempts = Column(Integer, default=0)
    patch_code = Column(Text, nullable=True)
    judge_verdict = Column(JSON, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Skill(Base):
    __tablename__ = "skills"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=False)
    code_template = Column(Text, nullable=True)
    task_type = Column(String(64), default="general")
    embedding = Column(Vector(384), nullable=True)
    success_count = Column(Integer, default=1)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    version = Column(Integer, nullable=False)
    prompt_text = Column(Text, nullable=False)
    created_by = Column(String(64), default="human")
    change_summary = Column(Text, nullable=True)
    performance_score = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TaskOutcome(Base):
    __tablename__ = "task_outcomes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(UUID(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    task_description = Column(Text, nullable=False)
    success = Column(Boolean, nullable=False)
    error_detail = Column(Text, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    tool_calls_count = Column(Integer, default=0)
    skills_used = Column(JSON, nullable=True)
    reflection = Column(JSON, nullable=True)
    zubbl_trajectory_id = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
