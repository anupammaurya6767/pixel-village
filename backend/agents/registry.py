import os
import uuid
from datetime import datetime
from sqlalchemy.orm import Session

from db.models import Agent, SpawnEvent
from db.checkpointer import get_checkpointer
from agents.village_agent import VillageAgent, AGENT_SYSTEM_PROMPT

# In-process agent map: agent_id → VillageAgent
_live_agents: dict[str, VillageAgent] = {}


def create_agent(
    db: Session,
    role: str,
    goal: str,
    name: str | None = None,
    parent_id: str | None = None,
    reason: str | None = None,
) -> VillageAgent:
    max_agents = int(os.getenv("MAX_AGENTS", 20))
    active = db.query(Agent).filter(Agent.is_active == True).count()
    if active >= max_agents:
        raise ValueError(f"Max agents ({max_agents}) reached.")

    agent_id = str(uuid.uuid4())
    agent_name = name or f"{role.title()}-{agent_id[:6]}"
    namespace = f"agent_{agent_id.replace('-', '_')}"

    system_prompt = AGENT_SYSTEM_PROMPT.format(
        name=agent_name,
        role=role,
        goal=goal,
    )

    db_agent = Agent(
        id=agent_id,
        name=agent_name,
        role=role,
        goal=goal,
        system_prompt=system_prompt,
        parent_id=parent_id,
        memory_namespace=namespace,
        is_active=True,
        metadata_={"spawned_at": datetime.utcnow().isoformat()},
    )
    db.add(db_agent)

    if parent_id or reason:
        db.add(SpawnEvent(
            parent_agent_id=parent_id,
            child_agent_id=agent_id,
            reason=reason or "initial spawn",
        ))

    db.commit()
    db.refresh(db_agent)

    checkpointer = get_checkpointer()
    agent = VillageAgent(
        agent_id=agent_id,
        name=agent_name,
        role=role,
        goal=goal,
        checkpointer=checkpointer,
    )
    _live_agents[agent_id] = agent
    print(f"✓ Spawned: {agent_name} [{role}] id={agent_id[:8]}")
    return agent


def get_agent(agent_id: str) -> VillageAgent | None:
    return _live_agents.get(agent_id)


def load_agent_from_db(db: Session, agent_id: str) -> VillageAgent | None:
    db_agent = db.query(Agent).filter(Agent.id == agent_id, Agent.is_active == True).first()
    if not db_agent:
        return None
    agent = VillageAgent(
        agent_id=str(db_agent.id),
        name=db_agent.name,
        role=db_agent.role,
        goal=db_agent.goal,
        checkpointer=get_checkpointer(),
    )
    _live_agents[agent_id] = agent
    return agent


def list_agents(db: Session) -> list[Agent]:
    return db.query(Agent).filter(Agent.is_active == True).all()
