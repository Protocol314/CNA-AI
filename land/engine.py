"""Host entry point for integrated land play and isolated adjudication fixtures.

The package name is a closed registry key. A checkpoint is private. Its
external digest must be obtained from an independent trusted manifest.
"""
import json
from types import MappingProxyType

from . import (calendar, column, convoys, custody, deployment, encounter, fleet, initial,
               maintenance, minefield, objectives, orders, organization, patrol, portage,
               raiders, rail, refit, remount, salvage, short_orders, terrain, theater,
               transit, weather, works, workshop, operations, recommission, campaign, short_game)
from . import disengage, fallback, rearguard, season_clock, service, site_orders
from . import exchange
from . import sortie
from . import field_campaign
from . import patrol_posts
from . import strength
from . import vacancies
from . import assault_balance
from . import redirect
from . import corrected
from . import corridors
from . import infrastructure
from . import breaching
from . import secondary
from . import commando
from . import interception
from . import armor_loss
from . import wreckage
from . import sealift
from . import naval
from . import landing
from . import offmap
from . import decoys
from . import leadership
from . import academy
from . import detachments
from . import modernization
from . import axis_pool
from . import cw_pool
from . import rail_service
from . import rolling_stock
from . import rail_operation
from . import first_line
from . import counter_exchanges
from . import artillery_refit
from . import reserve_trucks
from . import opening_armor
from . import opening_repairs
from . import opening_depots
from . import opening_lift
from . import opening_march
from . import short_column
from . import short_training
from . import front_approach
from . import front_commitment
from . import front_outcome
from . import front_losses
from . import front_guards
from . import front_sequence
from . import front_operation
from .kernel import Session, canonical, digest, replay, require, token

_COMPONENTS = (calendar, column, convoys, custody, deployment, encounter, fleet, initial,
               maintenance, minefield, objectives, orders, organization, patrol, portage,
               raiders, rail, refit, remount, salvage, short_orders, terrain, theater,
               transit, weather, works, workshop)
_LINKED = (operations, recommission, campaign, short_game)
_REGISTRY = MappingProxyType({x.name:x for x in _COMPONENTS+_LINKED})
require(len(_REGISTRY) == len(_COMPONENTS)+len(_LINKED), "DUPLICATE_COMPONENT")
_REVIEW_GROUP = (
    front_operation,
    front_sequence,
    front_guards,
    front_losses,
    front_outcome,
    front_commitment,
    front_approach,
    short_training,
    short_column,
    opening_march,
    opening_lift,
    opening_depots,
    opening_repairs,
    opening_armor,
    reserve_trucks,
    artillery_refit,
    counter_exchanges,
    first_line,
    rail_operation,
    rolling_stock,
    rail_service,
    cw_pool,
    axis_pool,
    modernization,
    detachments,
    academy,
    leadership,
    decoys,
    offmap,
    landing,
    naval,
    sealift,
    wreckage,
    armor_loss,
    interception,
    commando,
    secondary,
    breaching,
    infrastructure,
    corridors,
    corrected,
    redirect,
    assault_balance, vacancies, strength, patrol_posts, field_campaign, sortie, exchange,
    site_orders, service, season_clock, fallback, disengage, rearguard,
)
_REVIEW = MappingProxyType({x.name:x for x in _REVIEW_GROUP})
require(len(_REVIEW) == len(_REVIEW_GROUP), "DUPLICATE_REVIEW_NAME")
require(not _REGISTRY.keys() & _REVIEW.keys(), "DUPLICATE_REVIEW")


def packages(*, review=False):
    """Preserve the original BF/BG population for pinned audit runs."""
    if review is False:
        return sorted(_REGISTRY)
    require(review is True, "LAND_REVIEW")
    return sorted(_REGISTRY.keys() | _REVIEW.keys())


class Engine:
    """Players receive only observe, candidates and submit through the host."""

    def __init__(self, domain, start, seed, *, profile="DEV-LAND"):
        require(token(domain) and (domain in _REGISTRY or domain in _REVIEW), "UNKNOWN_PACKAGE")
        self._source = canonical(dict(domain=domain,start=start,seed=seed,profile=profile))
        self._domain = _REGISTRY[domain] if domain in _REGISTRY else _REVIEW[domain]
        self._session = Session(self._domain,start,seed,profile=profile)

    @property
    def state(self):
        return self._session.state

    @property
    def version(self):
        return self._session.version

    @property
    def integrated(self):
        return self._domain in _LINKED

    def disposition(self):
        """Host-only development scope. Integration never confers eligibility."""
        from .qualification import Disposition, assess
        if self._domain is site_orders:
            return Disposition("LOCATION_REVIEW",site_orders.status(self.state))
        if self._domain is service:
            return Disposition("SERVICE_REVIEW",self.state["phase"])
        if self._domain is season_clock:
            return Disposition("WEATHER_REVIEW",self.state["phase"])
        if self._domain is fallback:
            return Disposition("RETREAT_REVIEW",self.state["status"])
        if self._domain is disengage:
            return Disposition("PRE_ASSAULT_REVIEW",self.state["status"])
        if self._domain is rearguard:
            return Disposition("ARRIVAL_REVIEW",self.state["status"])
        if self._domain is exchange:
            return Disposition("FIRE_REVIEW",self.state["status"])
        if self._domain is sortie:
            return Disposition("PATROL_REVIEW",self.state["status"])
        if self._domain is field_campaign:
            return Disposition("FIELD_REVIEW",self.state["status"])
        if self._domain is patrol_posts:
            return Disposition("GUARD_REVIEW",self.state["status"])
        if self._domain is strength:
            return Disposition("POWER_REVIEW",self.state["phase"])
        if self._domain is vacancies:
            return Disposition("VACANCY_REVIEW",self.state["phase"])
        if self._domain is assault_balance:
            return Disposition("ASSAULT_REVIEW",self.state["phase"])
        if self._domain is redirect:
            return Disposition("REDIRECT_REVIEW",self.state["phase"])
        if self._domain is corrected:
            return Disposition("CORRECTION_REVIEW",self.state["phase"])
        if self._domain is corridors:
            return Disposition("CORRIDOR_REVIEW",self.state["phase"])
        if self._domain is infrastructure:
            return Disposition("CONSTRUCTION_REVIEW",self.state["phase"])
        if self._domain is breaching:
            return Disposition("BREACH_REVIEW",self.state["phase"])
        if self._domain is secondary:
            return Disposition("SECONDARY_REVIEW",self.state["phase"])
        if self._domain is commando:
            return Disposition("COMMANDO_REVIEW",self.state["phase"])
        if self._domain is interception:
            return Disposition("INTERCEPTION_REVIEW",self.state["phase"])
        if self._domain is armor_loss:
            return Disposition("ARMOR_LOSS_REVIEW",self.state["phase"])
        if self._domain is wreckage:
            return Disposition("WRECKAGE_REVIEW",self.state["phase"])
        if self._domain is sealift:
            return Disposition("SEALIFT_REVIEW",self.state["phase"])
        if self._domain is naval:
            return Disposition("NAVAL_REVIEW",self.state["phase"])
        if self._domain is landing:
            return Disposition("LANDING_REVIEW",self.state["phase"])
        if self._domain is offmap:
            return Disposition("OFFMAP_REVIEW",self.state["phase"])
        if self._domain is decoys:
            return Disposition("DECOY_REVIEW",self.state["phase"])
        if self._domain is leadership:
            return Disposition("COMMAND_REVIEW",self.state["phase"])
        if self._domain is academy:
            return Disposition("TRAINING_REVIEW",self.state["phase"])
        if self._domain is detachments:
            return Disposition("BATTLEGROUP_REVIEW",self.state["phase"])
        if self._domain is modernization:
            return Disposition("MODERNIZATION_REVIEW",self.state["phase"])
        if self._domain is axis_pool:
            return Disposition("AXIS_POOL_REVIEW",self.state["phase"])
        if self._domain is cw_pool:
            return Disposition("COMMONWEALTH_POOL_REVIEW",self.state["phase"])
        if self._domain is rail_service:
            return Disposition("RAIL_REVIEW",self.state["phase"])
        if self._domain is rolling_stock:
            return Disposition("RAIL_AUTHORITY_REVIEW",self.state["phase"])
        if self._domain is rail_operation:
            return Disposition("RAIL_OPERATION_REVIEW",self.state["status"])
        if self._domain is first_line:
            return Disposition("TRUCK_REVIEW",self.state["status"])
        if self._domain is counter_exchanges:
            return Disposition("COUNTER_REVIEW",self.state["status"])
        if self._domain is artillery_refit:
            return Disposition("REFIT_REVIEW",self.state["status"])
        if self._domain is reserve_trucks:
            return Disposition("RESERVE_TRUCK_REVIEW",self.state["status"])
        if self._domain is opening_armor:
            return Disposition("ARMOR_SETUP_REVIEW",self.state["status"])
        if self._domain is opening_repairs:
            return Disposition("OPENING_REPAIR_REVIEW",self.state["status"])
        if self._domain is opening_depots:
            return Disposition("DEPOT_SETUP_REVIEW",self.state["status"])
        if self._domain is opening_lift:
            return Disposition("INFANTRY_LIFT_REVIEW",self.state["status"])
        if self._domain is opening_march:
            return Disposition("OPENING_MARCH_REVIEW",self.state["status"])
        if self._domain is short_column:
            return Disposition("SHORT_COLUMN_REVIEW",self.state["phase"])
        if self._domain is short_training:
            return Disposition("SHORT_TRAINING_REVIEW",self.state["phase"])
        if self._domain is front_approach:
            return Disposition("OPENING_CONTACT_REVIEW",self.state["status"])
        if self._domain is front_commitment:
            return Disposition("FRONT_COMMITMENT_REVIEW",self.state["status"])
        if self._domain is front_outcome:
            return Disposition("FRONT_OUTCOME_REVIEW",self.state["phase"])
        if self._domain is front_losses:
            return Disposition("FRONT_LOSSES_REVIEW",self.state["phase"])
        if self._domain is front_guards:
            return Disposition("FRONT_GUARDS_REVIEW",self.state["phase"])
        if self._domain is front_sequence:
            return Disposition("FRONT_SEQUENCE_REVIEW",self.state["phase"])
        if self._domain is front_operation:
            return Disposition("FRONT_OPERATION_REVIEW",self.state["phase"])
        return assess(self._domain.name,self.state)

    def observe(self, actor):
        return self._session.observe(actor)

    def candidates(self, actor):
        return self._session.candidates(actor)

    def submit(self, uid, version, actor, action, args):
        return self._session.submit(uid,version,actor,action,args)

    def record(self):
        return self._session.record()

    def checkpoint(self):
        return json.loads(self._source) | {"record":self.record()}


def restore(bundle, *, expected):
    frozen = json.loads(canonical(bundle))
    require(type(frozen) is dict and frozen.keys() == {"domain","start","seed","profile","record"}
            and digest(frozen) == expected, "LAND_MANIFEST")
    record = frozen.pop("record")
    try:
        game = Engine(**frozen)
        game._session = replay(game._domain,frozen["start"],frozen["seed"],record)
    except (TypeError,KeyError,AttributeError,IndexError) as exc:
        raise ValueError("LAND_REPLAY_SCHEMA") from exc
    return game
