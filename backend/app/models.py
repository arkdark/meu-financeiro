from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal
from typing import Any

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Boolean, Date, DateTime, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db, login_manager


def default_preferences() -> dict[str, Any]:
    widgets = [
        {"id": "cards", "visible": True},
        {"id": "expense_bars", "visible": True},
        {"id": "expense_ranking", "visible": True},
    ]
    return {
        "dashboard": {
            "individual": [dict(w) for w in widgets],
            "general": [dict(w) for w in widgets],
        }
    }


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=default_preferences, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    movements: Mapped[list["Movement"]] = relationship(
        "Movement", foreign_keys="Movement.user_id", back_populates="user"
    )
    ai_conversations: Mapped[list["AiConversation"]] = relationship(
        "AiConversation", back_populates="user", cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self, include_preferences: bool = False) -> dict[str, Any]:
        data = {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "is_admin": self.is_admin,
            "active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_preferences:
            data["preferences"] = self.preferences or default_preferences()
        return data


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class CaixaAccount(db.Model):
    __tablename__ = "caixa_accounts"
    __table_args__ = (
        CheckConstraint("kind in ('despesa', 'receita')", name="ck_caixa_kind"),
        CheckConstraint(
            "(kind = 'despesa' and expense_type in ('fixa', 'variavel')) or "
            "(kind = 'receita' and expense_type is null)",
            name="ck_caixa_expense_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # despesa | receita
    expense_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # fixa | variavel | null
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    movements: Mapped[list["Movement"]] = relationship("Movement", back_populates="caixa_account")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "expense_type": self.expense_type,
            "color": self.color,
            "active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Movement(db.Model):
    __tablename__ = "movements"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_movement_amount_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    caixa_account_id: Mapped[int] = mapped_column(ForeignKey("caixa_accounts.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    movement_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    is_realized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    realized_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    caixa_account: Mapped["CaixaAccount"] = relationship("CaixaAccount", back_populates="movements")
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], back_populates="movements")
    created_by: Mapped["User | None"] = relationship("User", foreign_keys=[created_by_id])

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "caixa_account_id": self.caixa_account_id,
            "caixa_account_name": self.caixa_account.name if self.caixa_account else None,
            "kind": self.caixa_account.kind if self.caixa_account else None,
            "user_id": self.user_id,
            "user_name": self.user.name if self.user else None,
            "description": self.description,
            "amount": float(self.amount),
            "movement_date": self.movement_date.isoformat() if self.movement_date else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "is_realized": self.is_realized,
            "realized_at": self.realized_at.isoformat() if self.realized_at else None,
            "created_by_id": self.created_by_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class AiSettings(db.Model):
    """Configuração global do chat IA (única linha, alterada apenas por administradores)."""

    __tablename__ = "ai_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(30), default="nvidia", nullable=False)
    model: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    personality: Mapped[str] = mapped_column(String(30), default="advisor", nullable=False)
    nvidia_api_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    openrouter_api_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class AiConversation(db.Model):
    __tablename__ = "ai_conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), default="Novo chat", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="ai_conversations")
    messages: Mapped[list["AiMessage"]] = relationship(
        "AiMessage",
        back_populates="conversation",
        order_by="AiMessage.id",
        cascade="all, delete-orphan",
    )
    actions: Mapped[list["AiAction"]] = relationship(
        "AiAction",
        back_populates="conversation",
        order_by="AiAction.id",
        cascade="all, delete-orphan",
    )

    def to_dict(self, include_messages: bool = False) -> dict[str, Any]:
        preview = ""
        if self.messages:
            preview = (self.messages[-1].content or "").replace("\n", " ").strip()[:100]
        data: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "message_count": len(self.messages),
            "preview": preview,
        }
        if include_messages:
            data["messages"] = [m.to_dict() for m in self.messages]
        return data


class AiMessage(db.Model):
    __tablename__ = "ai_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("ai_conversations.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    conversation: Mapped["AiConversation"] = relationship("AiConversation", back_populates="messages")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "content": self.content,
            "model": self.model,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AiAction(db.Model):
    """Ação de escrita proposta pela IA que aguarda aprovação do usuário."""

    __tablename__ = "ai_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("ai_conversations.id"), nullable=False, index=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("ai_messages.id"), nullable=True, index=True)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    arguments: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    summary: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)  # pending | approved | rejected | failed
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    conversation: Mapped["AiConversation"] = relationship("AiConversation", back_populates="actions")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "message_id": self.message_id,
            "tool_name": self.tool_name,
            "arguments": self.arguments or {},
            "summary": self.summary,
            "status": self.status,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
        }
