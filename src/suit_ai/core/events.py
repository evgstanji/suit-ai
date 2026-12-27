from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

MAX_SUIT_ENERGY = 200.0

Energy = Annotated[float, Field(ge=0, le=MAX_SUIT_ENERGY)]
Damage = Annotated[float, Field(ge=0)]
Identifier = Annotated[str, Field(min_length=1)]


class SuitMode(StrEnum):
    ARMOR = "ARMOR"
    STRENGTH = "STRENGTH"
    SPEED = "SPEED"
    CLOAK = "CLOAK"


class ModeChangeSource(StrEnum):
    PLAYER = "PLAYER"
    SUIT_AUTO = "SUIT_AUTO"
    AGENT = "AGENT"


class BaseGameEvent(BaseModel):
    """
    Базовый контракт событий игрового мира.

    Событие представляет уже произошедший факт и не может
    изменяться после создания.

    Каждое событие принадлежит конкретному экземпляру мира (world_instance_id).
    После загрузки сохранения используется новый экземпляр,
    поскольку состояние мира и игровое время могут откатиться.

    Порядок событий определяется полем sequence_number
    внутри одного экземпляра.
    """

    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, allow_inf_nan=False
    )
    unix_timestamp_seconds: float = Field(
        description="Когда событие произошло в реальном мире"
    )
    game_time_seconds: float = Field(
        ge=0.0, description="Когда событие произошло внутри игры"
    )

    # Уникальный id экземпляра мира при прохождении
    # может меняться при:
    # - Запуск нового уровня
    # - Успешная загрузка сохранения
    # - Перезапуск уровня
    # - Переход на другую карту
    # Используется для отбрасывания событий предыдущего мира
    world_instance_id: Identifier

    # Последовательный номер события. В связке с world_instace_id образует
    # уникальный идентификатор события
    sequence_number: int = Field(ge=0)

    @property
    def get_event_id(self) -> str:
        """Уникальный идентификатор (id) игрового события"""
        return f"{self.world_instance_id}:{self.sequence_number}"


class PlayerDamagedEvent(BaseGameEvent):
    event_type: Literal["player.damaged"] = "player.damaged"
    attacker_id: Identifier | None

    # Полученый урон может превышать исходящий из-за балансировки
    # урона NPC в SinglePlayer:CxpPlayerDamageFromAI.
    # Примеры из Game.log:
    # hit=122.0 taken=0.0  — броня поглотила урон.
    # hit=84.0  taken=89.6 — балансировка увеличила урон.
    incoming_damage: Damage
    damage_taken: Damage

    # Типы урона: bullet, collision, frag, fire, melee, grenade, armor_spall
    # другие типы урона пока неизвестны
    damage_type: str

    # Значение здоровья может быть отрицательным. CryEngine ограничивает здоровье только сверху.
    # Условие смерти персонажа: health <= 0.
    # Источник: Actor.cpp, CActor::SetHealth.
    health_before: int
    health_after: int

    suit_energy_before: Energy | None
    suit_energy_after: Energy
    suit_mode_current: SuitMode
    map_area: str | None


class PlayerDiedEvent(BaseGameEvent):
    event_type: Literal["player.died"] = "player.died"
    killer_id: Identifier | None
    map_area: str | None
    suit_mode_current: SuitMode
    suit_energy_current: Energy
    health_after: int = Field(le=0)


class SuitModeChangedEvent(BaseGameEvent):
    event_type: Literal["suit.mode_changed"] = "suit.mode_changed"
    suit_mode_previous: SuitMode
    suit_mode_new: SuitMode
    suit_energy_current: Energy
    change_source: ModeChangeSource


class CheckpointLoadedEvent(BaseGameEvent):
    event_type: Literal["world.checkpoint_loaded"] = "world.checkpoint_loaded"

    # Предыдущий уникальный id экземпляра игрового мира
    world_instance_id_previous: Identifier | None

    checkpoint_id: Identifier
    map_area: str | None


GameEvent = Annotated[
    PlayerDamagedEvent | SuitModeChangedEvent | PlayerDiedEvent | CheckpointLoadedEvent,
    Field(discriminator="event_type"),
]
game_event_adapter = TypeAdapter(GameEvent)
