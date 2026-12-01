"""A radiátor szelepek hőmérőjének automata kalibrációja (2.11).

Miért kell: a szelep a radiátor mellett méri a hőmérsékletet, ezért a szoba valódi hőmérsékletétől
eltérhet. A szelep a saját mérése alapján nyit és zár, így téves méréssel a szoba túl hideg vagy túl
meleg marad. A plugin ismeri a szoba hőmérőjét: ezt veszi referenciának, és a szelep kalibrációs
értékét (a Meross LAN "Calibration" szám-entitása) úgy állítja, hogy a szelep mérése a szoba
hőmérőjét kövesse. A fő kazán termosztátot nem érinti.

Mikor mér: csak akkor, ha a radiátor már kihűlt. Fűtés közben a forró radiátor a szelepet melegebbnek
mutatja, és egy ilyenkor végzett "korrekció" a kihűlt radiátornál rossz irányba tolná a szelepet.
Csendes időnek az számít, ha a kazán (vagy a szelep) legalább `CAL_QUIET_SECONDS` ideje nem fűt.
Mérés közben a szoba hőmérőjének is stabilnak kell lennie, nem lehet nyitott ablak, szelepemelés vagy
külső követés (Meross LAN "Tracked sensor").

2.16.2: a csendes idő alsó határa 45 perc (korábban 90, ami fűtési időben alig telt le). A kihűlést ezen felül a
szelep mérésének csúszása igazolja: a hat minta eltérésére (szoba hőmérő - szelep) illesztett egyenes meredeksége
`CAL_MAX_DRIFT` (0,6 °C/óra) alatt kell maradjon. A gyorsan hűlő radiátornál a mérés hamarabb indul, a lassúnál
tovább vár; amíg a szelep mérése csúszik, ugyanúgy a becslés dolgozik, mint a kihűlésre váráskor.

Hogyan dönt: több mérés mediánjából számolja az eltérést (szoba hőmérő - szelep). Csak stabil
mérésből, a küszöbnél nagyobb és a hihetőségi határon belüli eltérést korrigál, a szám-entitás
lépésközére kerekítve, az eredeti kalibrációtól legfeljebb `CAL_MAX_TOTAL` fokra.

TRV eltolás (2.12): a szelep saját szabályzása arányos, ezért kis eltérésnél csak részben nyit, és a
szoba lassan vagy sehogy sem melegszik fel. Szobánként megadható eltolás (`trv_offset`, °C) esetén a
kalibráció nem a szoba hőmérőjére, hanem annál ennyivel hidegebb értékre állítja a szelep mérését. A
szelep így a cél alatti szobában mindig teljesen nyit, a célhőmérséklet (a szelepen beállított érték)
pedig változatlan marad. Ez ugyanaz, mintha a szelep célját az eltolással megemelnénk, de nem kell
célhőmérsékletet írni, és ha a HA leáll, a szelepen tartósan csak az eltolásnyi eltérés marad.
Következménye: ha a kazán más szobáknak fűt, ez a szoba a céljánál legfeljebb az eltolásnyival
melegebb lehet. Az eltolás 0 (ki), vagy abszolút értékben legalább 0,5 °C (2.15-től): a szelep kalibrációjának
legkisebb lépése 0,5 °C, kisebb érték nem érvényesülne.

Az eltolás előjele (2.17): a beállított TRV eltolás előjeles, a Meross LAN kalibráció számával azonos előjellel: a plusz érték
azt jelenti, hogy a szelep a szoba hőmérőjénél melegebbet mutat (a szám felfelé mozdul), a mínusz azt, hogy hidegebbet (a szám
lefelé). A belső számolás változatlanul "ennyivel hidegebbet mutat a szelep" értéket használ (`RoomStatus.trv_bias`, a szoba
hőmérője mínusz a szelep mérése, ez a beállított eltolás ellentettje); a felhasználónak szóló kimenetek (napló, attribútumok)
a beállítás előjelét mutatják. A mentett `ValveCal` adatok (`target`, `pending.bias`) a belső értéket tárolják, ezeket az
előjel-váltás nem érinti.

Szelepenkénti eltolás (2.18): a több szelepes szobában az egyes szelepek eltolása külön is megadható. A kalibráció eleve
szelepenként számol (`ValveCal`), ezért csak azt kell eldönteni, melyik eltolást használja az adott szelep: az egyedit
(`RoomStatus.valve_offsets`), ennek hiányában a szobáét (`RoomStatus.offset_for` / `bias_for`). Egy szelep eltolásának
megváltoztatása csak az adott szelepet mozdítja el, a szoba többi szelepéhez nem nyúl.

Az eltolás megváltoztatása (2.14): a kalibráció additív, ezért ha a szelep az előző eltoláshoz volt beállítva
(a plugin ezt tartósan megjegyzi), az új eltoláshoz a kalibrációt pontosan az eltolások különbségével kell
elmozdítani, mérés és kihűlt radiátor nélkül. Így a 0,5 °C-os váltás is, és a fűtés közbeni váltás is percek
alatt érvényesül; a pontos beállítást a következő csendes mérés igazolja.

Az eltolás megváltoztatása (2.16): a szám kézi átállítása (Meross alkalmazás, másik automatika) nem akadály: a
kalibráció additív, ezért a szelep mostani igazítása a rögzítettből kiszámolható, és az új eltolás ehhez képest azonnal
érvényesül. Ha a szelep igazítása nem ismert (új szelep, a rögzítés elveszett), és a radiátor nem hűlt ki (fűtési
időben ez órákig, akár soha nem következik be), a plugin nem vár a mérésre: a mostani értékből, illetve a plugin által
mozgatott eredeti értékből becsül, azonnal módosít, a következő csendes mérés pedig szűk tűréssel ellenőrzi és
szükség esetén javítja. Csendes radiátornál, próbaüzemben és hibapont után a mérés-alapú út dönt. Az eltolás-váltás
(a felhasználó kérése) napi keretét nem a mérésből számolt módosítások 4-es korlátja szabja meg (`CAL_MAX_PER_DAY_USER`).
Ha a szám az utolsó módosítás után (a 60 másodperces megerősítés után is) a régi értékre áll vissza, a hub nem fogadta
el az új értéket (vagy kézzel visszaállították): ezt figyelmeztetés jelzi a naplóban.

Mi védi a beállítást:
- Minden módosítás előtt "előre írt" rekord kerül a lemezre; újraindítás után a plugin a szám-entitás
  állapotából tudja, megtörtént-e a módosítás, és a korlátozások (időköz, napi darabszám) tovább élnek.
- A módosítás után új, stabil mérést vár (a hub ritkán jelent), és csak akkor korrigál újra, ha az
  előző módosítás igazoltan közelebb vitte a szelepet a szoba hőmérőjéhez. Ha nem (a szelep nem veszi
  figyelembe, vagy éppen rossz irányba hat), visszaállítja az előző értéket; két egymás utáni
  hatástalan módosítás után a szelepet felfüggeszti és Javítások (Repairs) üzenetet küld.
- 2.19: a hatástalannak mért módosítást nem állítja vissza azonnal. A két mérés (előtte és utána) más hőállapotban
  készül, és a szelep és a szoba természetes különbségének elmozdulása egy jó módosítást is hatástalannak mutathat:
  az első sikertelen ellenőrzés után `CAL_RETEST_SECONDS` múlva újra mér, és csak a második sikertelen ellenőrzés
  számít hibapontnak. A felfüggesztés fokozatos (1, 3, majd 7 nap), a lejárta után a hibapontok nullázódnak. A
  felfüggesztést a szelep TRV eltolásának átállítása (a felhasználó kérése) és a `reset_calibration` szolgáltatás
  is feloldja: korábban a felfüggesztett szelep az új eltolást sem kapta meg.
- Próbaüzem: csak naplóz és eseményt küld, a szelepet nem módosítja (függő visszaállítást sem hajt végre).

A szelep állapotkódjai (`status`): off (a szobában ki van kapcsolva), waiting, sampling, verifying,
ok, proposed (próbaüzem), suspended, failed, tracker, no_entity, unavailable, implausible, limit, error.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later

from . import trvlog
from .const import (
    CAL_BIAS_MIN_SHIFT,
    CAL_CONFIRM_SECONDS,
    CAL_DISCOVERY_RETRY,
    CAL_FIRST_THRESHOLD,
    CAL_GLOBAL_SPACING,
    CAL_GUESS_MAX,
    CAL_IDLE_KEEP_SECONDS,
    CAL_JUDGE_MIN,
    CAL_LATE_REVERT_SECONDS,
    CAL_LATE_REVERTS_MAX,
    CAL_MAX_DIFF,
    CAL_MAX_DRIFT,
    CAL_MAX_PER_DAY,
    CAL_MAX_PER_DAY_USER,
    CAL_MAX_RANGE,
    CAL_MAX_ROOM_SPREAD,
    CAL_MAX_SAMPLES,
    CAL_MAX_SPREAD,
    CAL_MAX_STRIKES,
    CAL_MAX_TOTAL,
    CAL_MAX_TREND,
    CAL_MIN_INTERVAL,
    CAL_MIN_SAMPLES,
    CAL_QUIET_SECONDS,
    CAL_READING_MAX,
    CAL_READING_MIN,
    CAL_RECHECK_SECONDS,
    CAL_RETEST_SECONDS,
    CAL_REVERT_TRIES,
    CAL_SAMPLE_MAX_AGE,
    CAL_SAMPLE_SECONDS,
    CAL_SETTLE_SECONDS,
    CAL_SUSPEND_SECONDS,
    CAL_SUSPEND_STEPS,
    CAL_TARGET_LIMIT,
    CAL_THRESHOLD,
    CAL_USER_SPACING,
    TRV_LOG_STATE_MIN_INTERVAL,
    TRV_OFFSET_MAX,
)

if TYPE_CHECKING:
    from .controller import BoilerController, RoomStatus

_LOGGER = logging.getLogger(__name__)

# a szám-entitás tartománya, ha az állapota nem adja meg (Meross MTS100 / MTS150)
DEFAULT_NUMBER_MIN = -5.0
DEFAULT_NUMBER_MAX = 5.0
DEFAULT_NUMBER_STEP = 0.5
_SAME = 0.05  # °C: ennyin belül két kalibrációs érték azonosnak számít
_NOT_TRACKING = ("off", "none", "unknown", "unavailable", "")
# a naplósor jelzése, ha a szelep korábbi igazítása nem mért, hanem becsült érték (2.15)
_GUESS_NOTE = " (a kiinduló érték becsült, a következő csendes mérés pontosítja)"


def _num(value: Any) -> float | None:
    """Véges szám vagy None."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _iso(ts: float | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _near(a: float, b: float) -> bool:
    return abs(a - b) < _SAME


def _ui(bias: float | None) -> float | None:
    """A belső "ennyivel hidegebbet mutat a szelep" érték (szoba hőmérője - szelep mérése) a felhasználónak látszó, előjeles
    eltolássá (a Meross LAN számával azonos előjel: a plusz melegebbet mutat). A nulla sosem lesz -0."""
    return None if bias is None else 0.0 - bias


def median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def round_to_step(value: float, step: float) -> float:
    """A lépésköz legközelebbi többszörösére kerekít (a fél lépés nulltól távolodva)."""
    if step <= 0:
        return value
    steps = math.floor(abs(value) / step + 0.5)
    return round(math.copysign(steps * step, value), 4) + 0.0


def drift_per_hour(samples: list[tuple[float, float, float, float]]) -> float:
    """2.16.2: a mért eltérés (szoba hőmérő - szelep) változási sebessége °C/órában.

    A minták tényleges időpontjaira illesztett egyenes meredeksége (legkisebb négyzetek): a hat mintás ablakban egy
    kiugró érték kevésbé téveszti meg, mint a két szélső minta különbsége. Pozitív: a szelep egyre hidegebbet mutat a
    szobánál (a radiátor hűl), negatív: egyre melegebbet. Ha az időpontok nem különböznek (nem értelmezhető meredekség),
    végtelen: a mérés ilyenkor nem indulhat."""
    count = len(samples)
    if count < 2:
        return math.inf
    mean_t = sum(s[0] for s in samples) / count
    mean_d = sum(s[1] for s in samples) / count
    spread_t = sum((s[0] - mean_t) ** 2 for s in samples)
    if spread_t <= 0:
        return math.inf
    return sum((s[0] - mean_t) * (s[1] - mean_d) for s in samples) / spread_t * 3600.0


def plan_offset(
    diff: float,
    offset: float,
    orig: float | None,
    low: float,
    high: float,
    step: float,
) -> float | None:
    """Az új kalibrációs érték a hátralévő korrekcióból; None, ha nincs mit módosítani.

    `diff` = a szelep mérésének kívánt és tényleges értéke közti különbség. Eltolás nélkül a kívánt
    mérés a szoba hőmérője, vagyis `diff` = szoba hőmérő - szelep mérése; eltolásnál a kívánt mérés a
    szoba hőmérője mínusz az eltolás. A cél: offset + diff, az eredeti értéktől legfeljebb
    `CAL_MAX_TOTAL` fokra, a szám-entitás határain belül, a lépésközre kerekítve.
    """
    base = offset if orig is None else orig
    target = offset + diff
    target = min(max(target, base - CAL_MAX_TOTAL), base + CAL_MAX_TOTAL)
    new = round_to_step(min(max(target, low), high), step)
    new = min(max(new, low), high)
    if abs(new - offset) < step / 2:
        return None
    return new


@dataclass
class ValveCal:
    """Egy szelep kalibrációs állapota. Az első blokk tartós (újraindítás után is megmarad)."""

    orig: float | None = None  # a kalibráció a plugin első módosítása előtt
    last_write: float = 0.0
    last_dry: float = 0.0
    writes: list[float] = field(default_factory=list)  # a módosítások ideje az utolsó 24 órában
    # módosítás, aminek a hatását még nem ellenőriztük: from, to, ts, diff, sent, done
    pending: dict[str, Any] | None = None
    # visszaállítás folyamatban: from (a rossz érték), to (az előző), n (próbálkozások), ts (utolsó)
    revert: dict[str, Any] | None = None
    strikes: int = 0
    suspended_until: float = 0.0
    last_ok: float | None = None
    last_diff: float | None = None
    last_adjusted: float | None = None
    # 2.14: mire volt beállítva a szelep utoljára: az eltolás (a szoba célja) és a kalibráció értéke ekkor.
    # Ebből tudja, hogy az eltolás megváltoztatásakor mennyivel kell a kalibrációt azonnal elmozdítani.
    target: float | None = None
    target_offset: float | None = None
    # 2.15: igazolta-e már egy mérés, hogy a szelep a rögzített eltoláson áll (szűk tűrés, amíg nem)
    aligned: bool = False
    # 2.15: a 2.14 előtti állományból betöltve: a szelep igazítása nincs rögzítve, egyszer becsülhető
    legacy: bool = False
    # 2.16: a késői visszaállások (a szám a megerősítés után a régi értékre állt vissza) ideje az utolsó 24 órában. Nem
    # törli a rendben lévő mérés: egy mérés a visszaállás előtt készült, tehát nem bizonyítja, hogy az eszköz megtartja az értéket.
    late_reverts: list[float] = field(default_factory=list)
    # 2.19: a felfüggesztés fokozata (hányadik felfüggesztés: 1, 3, majd 7 nap), a kívánt eltolás a felfüggesztéskor (ha a
    # felhasználó átállítja, a felfüggesztés feloldódik), és a felfüggesztés oka (a kártyákhoz)
    susp_level: int = 0
    susp_bias: float | None = None
    susp_why: str | None = None
    # 2.19: az utolsó lezárt mérés ideje (akkor is, ha módosítás lett belőle); a `last_ok` a rendben talált mérésé
    last_measured: float | None = None

    # --- nem tartós (újraindítás után újraépül)
    guessed: bool = False  # a rögzített igazítás becslésből jön (a naplósorban jelezzük)
    drift: float | None = None  # 2.16.2: a legutóbb mért csúszás (°C/óra), a naplósorhoz
    samples: list[tuple[float, float, float, float]] = field(default_factory=list)  # (idő, eltérés, kalibráció, szoba)
    next_sample: float = 0.0
    settle_until: float = 0.0
    recheck_until: float = 0.0
    idle_since: float | None = None
    dry_logged: tuple[float, float, float] | None = None  # a próbaüzemben utoljára jelzett eltolás-váltás
    traced: tuple[str, str | None] | None = None  # a TRV-naplóba utoljára írt (állapot, ok)
    traced_ts: float = 0.0
    status: str = "waiting"
    reason: str | None = None
    offset: float | None = None
    proposed: float | None = None
    err_logged: float = 0.0
    last_from: float | None = None  # a szám értéke az utolsó elküldött módosítás előtt (a késői visszaállás észleléséhez)
    revert_logged: float = 0.0
    wait_until: float = 0.0  # a sebesség-korlát (időköz / napi darabszám / szünet) várhatóan eddig tart
    blind_noted: tuple | None = None  # a becslés utoljára naplózott "nincs mit módosítani" magyarázata (nem ismétlődik)
    recheck_bias: float | None = None  # a kívánt eltolás, amikor a mérés lezárult (ha változik, az újramérés nem vár)
    blind_hold_until: float = 0.0  # hatástalan módosítás után eddig nem becsül (a mérés-alapú út időköze érvényes)
    # 2.19: a még nem igazolt szelep már kapott egy lépésnyi, mérésből számolt finomítást: a következő mérés a széles tűréssel
    # dönt, hogy a mérési zaj ne léptesse oda-vissza (új eltolásnál, elfelejtett igazításnál és rendben talált mérésnél törlődik)
    fine_done: bool = False

    # ------------------------------------------------------------------ mentés / betöltés
    def to_dict(self) -> dict[str, Any]:
        return {
            "orig": self.orig,
            "last_write": self.last_write,
            "last_dry": self.last_dry,
            "writes": list(self.writes),
            "pending": dict(self.pending) if self.pending else None,
            "revert": dict(self.revert) if self.revert else None,
            "strikes": self.strikes,
            "suspended_until": self.suspended_until,
            "last_ok": self.last_ok,
            "last_diff": self.last_diff,
            "last_adjusted": self.last_adjusted,
            "target": self.target,
            "target_offset": self.target_offset,
            "aligned": self.aligned,
            "legacy": self.legacy,
            "late_reverts": list(self.late_reverts),
            "susp_level": self.susp_level,
            "susp_bias": self.susp_bias,
            "susp_why": self.susp_why,
            "last_measured": self.last_measured,
        }

    def forget_target(self) -> None:
        """A szelep igazítása már nem ismert (a módosítás nem érvényesült, vagy közben átállították a számot)."""
        self.target = self.target_offset = None
        self.aligned = self.guessed = False
        self.fine_done = False

    def has_state(self) -> bool:
        """Érdemes-e menteni (volt-e már módosítás, függő művelet vagy felfüggesztés)."""
        return bool(
            self.orig is not None
            or self.pending
            or self.revert
            or self.strikes
            or self.suspended_until
            or self.writes
            or self.late_reverts
            or self.target is not None
        )

    @classmethod
    def from_dict(cls, raw: Any, now_ts: float) -> "ValveCal | None":
        """Ellenőrzött betöltés: a hibás vagy értelmetlen érték kimarad."""
        if not isinstance(raw, dict):
            return None
        cal = cls()
        orig = _num(raw.get("orig"))
        if orig is not None and abs(orig) <= 10:
            cal.orig = orig
        for key in ("last_write", "last_dry"):
            value = _num(raw.get(key))
            if value is not None and 0 < value <= now_ts + 60:
                setattr(cal, key, value)
        for key in ("last_ok", "last_adjusted", "last_measured"):
            value = _num(raw.get(key))
            if value is not None and 0 < value <= now_ts + 60:
                setattr(cal, key, value)
        diff = _num(raw.get("last_diff"))
        if diff is not None and abs(diff) <= 50:
            cal.last_diff = diff
        writes = raw.get("writes")
        if isinstance(writes, list):
            cal.writes = sorted(
                t for t in (_num(x) for x in writes) if t is not None and now_ts - 86400 < t <= now_ts + 60
            )
        reverts = raw.get("late_reverts")
        if isinstance(reverts, list):
            cal.late_reverts = sorted(
                t for t in (_num(x) for x in reverts) if t is not None and now_ts - 86400 < t <= now_ts + 60
            )[-CAL_LATE_REVERTS_MAX:]
        pending = raw.get("pending")
        if isinstance(pending, dict):
            frm, to = _num(pending.get("from")), _num(pending.get("to"))
            ts, diff_before = _num(pending.get("ts")), _num(pending.get("diff"))
            if (
                None not in (frm, to, ts, diff_before)
                and abs(frm) <= 10
                and abs(to) <= 10
                and 0 < ts <= now_ts + 60
                and abs(diff_before) <= 50
            ):
                bias = _num(pending.get("bias"))
                cal.pending = {
                    "from": frm,
                    "to": to,
                    "ts": ts,
                    "diff": diff_before,
                    "sent": bool(pending.get("sent")),
                    "done": bool(pending.get("done")),
                    "judge": pending.get("judge") is not False,  # az eltolás-váltás hatását nem ítéljük meg
                    "bias": bias if bias is not None and abs(bias) <= TRV_OFFSET_MAX else None,
                }
                # 2.19: az első sikertelen ellenőrzés után az újramérés ideje (a második sikertelen számít hibapontnak)
                retest = _num(pending.get("retest"))
                if pending.get("fails") and retest is not None and 0 < retest <= now_ts + CAL_RETEST_SECONDS + 60:
                    cal.pending["fails"] = 1
                    cal.pending["retest"] = retest
        revert = raw.get("revert")
        if isinstance(revert, dict):
            frm, to = _num(revert.get("from")), _num(revert.get("to"))
            if None not in (frm, to) and abs(frm) <= 10 and abs(to) <= 10:
                tries = _num(revert.get("n"))
                last = _num(revert.get("ts"))
                cal.revert = {
                    "from": frm,
                    "to": to,
                    "n": min(max(int(tries), 0), CAL_REVERT_TRIES) if tries is not None else 0,
                    "ts": last if last is not None and 0 < last <= now_ts + 60 else 0.0,
                }
        target, target_offset = _num(raw.get("target")), _num(raw.get("target_offset"))
        # 2.16: a rögzített igazítás negatív is lehet (a szelep melegebbet mutat a szoba hőmérőjénél), és a szám kézi
        # átállítása után a számolt érték a 0..3 °C-os eltolás-tartományon kívülre is eshet
        if target is not None and target_offset is not None and abs(target) <= CAL_TARGET_LIMIT and abs(target_offset) <= 10:
            cal.target, cal.target_offset = target, target_offset
            cal.aligned = raw.get("aligned") is True
        # a "legacy" kulcs hiánya a 2.14 vagy régebbi állományt jelzi: ott a rögzített igazítás még ismeretlen
        legacy = raw.get("legacy")
        cal.legacy = (legacy is None or legacy is True) and cal.orig is not None and cal.target is None
        strikes = _num(raw.get("strikes"))
        cal.strikes = min(max(int(strikes), 0), CAL_MAX_STRIKES) if strikes is not None else 0
        until = _num(raw.get("suspended_until"))
        if until is not None and now_ts < until <= now_ts + CAL_SUSPEND_SECONDS + 60:
            cal.suspended_until = until
        elif until is not None and 0 < until <= now_ts:
            # 2.19: a felfüggesztés a leállás alatt járt le: a hibapontok ugyanúgy nullázódnak, mintha futás közben járt volna le
            cal.strikes = 0
        level = _num(raw.get("susp_level"))
        cal.susp_level = min(max(int(level), 0), len(CAL_SUSPEND_STEPS)) if level is not None else 0
        susp_bias = _num(raw.get("susp_bias"))
        if susp_bias is not None and abs(susp_bias) <= TRV_OFFSET_MAX:
            cal.susp_bias = susp_bias
        if isinstance(raw.get("susp_why"), str):
            cal.susp_why = raw["susp_why"][:40]
        return cal


def _number_score(entry: Any) -> int:
    """Mennyire valószínű, hogy a regisztrált szám-entitás a szelep hőmérséklet-kalibrációja."""
    key = (getattr(entry, "translation_key", None) or "").lower()
    if key == "calibration_temperature":
        return 3  # Meross LAN
    name = getattr(entry, "original_name", None) or getattr(entry, "name", None) or ""
    text = f"{entry.entity_id} {name}".lower()
    if "humid" in text:
        return 0
    if "temp" in text and "adjust" in text:
        return 2  # a Meross LAN 5.x neve: "Adjust temperature" (az entitás-azonosító a frissítés után is megmarad)
    if "temp" in text and ("calibrat" in text or "offset" in text):
        return 1  # más integrációk szelepei (pl. Zigbee2MQTT local_temperature_calibration)
    return 0


def _is_tracker(entry: Any) -> bool:
    """A Meross LAN "Tracked sensor" választója (külső hőmérő követése)."""
    key = (getattr(entry, "translation_key", None) or "").lower()
    uid = (getattr(entry, "unique_id", None) or "").lower()
    return key == "tracked_sensor" or "tracked_sensor" in uid or "tracked_sensor" in entry.entity_id.lower()


def _motor_entry(entry: Any) -> bool:
    """2.19.4: a Meross LAN hub-szelep "Motor position" szenzora (motorCurLocation: a motor állása impulzusban, 0 = zárva)."""
    uid = (getattr(entry, "unique_id", None) or "").lower()
    name = (getattr(entry, "original_name", None) or "").lower()
    return "motorcurlocation" in uid or entry.entity_id.lower().endswith("_motor_position") or name == "motor position"


def _patch_entry(entry: Any) -> bool:
    """2.19.4: a Meross LAN "Patch hvacaction" kapcsolója. Bekapcsolva a szelep "fűt / nem fűt" jelentése a cél és a mérés
    összevetése (fűt, ha a cél nagyobb a mérésnél), nem a motor állása."""
    uid = (getattr(entry, "unique_id", None) or "").lower()
    return "patch_hvacaction" in uid or "patch_hvacaction" in entry.entity_id.lower()


def discover_valve_state_entities(hass: Any, valve_id: str) -> dict[str, Any]:
    """2.19.4: a szelep valódi állapotához tartozó entitások ugyanazon az eszközön: a motor-pozíció szenzor (ha be van
    kapcsolva), az, hogy van-e kikapcsolt motor-pozíció szenzor, és a "Patch hvacaction" kapcsoló.
    {motor, motor_disabled, patch}"""
    info: dict[str, Any] = {"motor": None, "motor_disabled": False, "patch": None}
    try:
        registry = er.async_get(hass)
        entry = registry.async_get(valve_id)
        device_id = getattr(entry, "device_id", None) if entry is not None else None
        if device_id:
            for item in er.async_entries_for_device(registry, device_id, include_disabled_entities=True):
                disabled = bool(getattr(item, "disabled", False))
                if item.domain == "sensor" and _motor_entry(item):
                    if disabled:
                        info["motor_disabled"] = True
                    elif info["motor"] is None:
                        info["motor"] = item.entity_id
                elif item.domain == "switch" and not disabled and _patch_entry(item):
                    info["patch"] = item.entity_id
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("%s: a motor-pozíció szenzor keresése nem sikerült: %s", valve_id, err)
    return info


def discover_entities(hass: Any, valve_id: str) -> dict[str, Any]:
    """A szelep kalibráció szám-entitása és (ha van) a külső követés választója: {number, tracker, reason}."""
    info: dict[str, Any] = {"number": None, "tracker": None, "reason": "not_found"}
    try:
        registry = er.async_get(hass)
        entry = registry.async_get(valve_id)
        device_id = getattr(entry, "device_id", None) if entry is not None else None
        if not device_id:
            info["reason"] = "no_device"
        else:
            best, best_score, disabled_only = None, 0, False
            for item in er.async_entries_for_device(registry, device_id, include_disabled_entities=True):
                disabled = bool(getattr(item, "disabled", False))
                if item.domain == "number":
                    score = _number_score(item)
                    if not score:
                        continue
                    if disabled:
                        disabled_only = True
                    elif score > best_score:
                        best, best_score = item.entity_id, score
                elif item.domain == "select" and not disabled and _is_tracker(item):
                    info["tracker"] = item.entity_id
            if best is not None:
                info["number"], info["reason"] = best, None
            elif disabled_only:
                info["reason"] = "disabled"
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("%s: a kalibráció-entitás keresése nem sikerült: %s", valve_id, err)
        info["reason"] = "error"
    return info


async def async_restore_numbers_on_remove(hass: Any, raw: Any) -> None:
    """2.19: az integráció törlésekor a szelepek kalibráció-számai visszakapják a plugin első módosítása előtti értéküket.

    Korábban a szelep-emelések visszaálltak, a kalibráció viszont nem: a plugin eltolása (például -1 °C) a szelepben maradt,
    és a szelep az integráció nélkül melegebbre fűtötte a szobát a beállítottnál. Csak azt a számot állítja vissza, amelyik
    még a plugin utolsó értékén áll (a rögzített igazítás vagy a függő módosítás értéke): ha közben kézzel máshova
    állították, nem írja felül. Amit nem tud visszaállítani (nem elérhető szelep, ismeretlen utolsó érték), azt a naplóban
    szelepenként megnevezi az eredeti értékkel együtt, hogy kézzel visszaállítható legyen."""
    if not isinstance(raw, dict):
        return
    for valve_id, rec in raw.items():
        if not isinstance(rec, dict):
            continue
        orig = _num(rec.get("orig"))
        if orig is None or abs(orig) > 10:
            continue  # a plugin ehhez a szelephez nem nyúlt
        number = discover_entities(hass, valve_id)["number"]
        state = hass.states.get(number) if number else None
        current = (
            None
            if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            else _num(state.state)
        )
        if number is None or current is None:
            _LOGGER.warning(
                "%s: a kalibráció-szám most nem érhető el, ezért nem állítottam vissza; az eredeti értéke %+g °C volt "
                "(a szelep Calibration számán kézzel visszaállítható)",
                valve_id,
                orig,
            )
            continue
        if _near(current, orig):
            continue  # már az eredeti értéken áll
        pending = rec.get("pending")
        known = [_num(rec.get("target_offset"))]
        if isinstance(pending, dict):
            known.append(_num(pending.get("to")))
        if not any(value is not None and _near(current, value) for value in known):
            _LOGGER.warning(
                "%s: a kalibráció-szám (%s) %+g °C-on áll, ami nem a plugin utolsó értéke (kézzel átállították?), ezért "
                "nem írom felül; a plugin első módosítása előtt %+g °C volt",
                valve_id,
                number,
                current,
                orig,
            )
            continue
        try:
            await hass.services.async_call(
                "number", "set_value", {"entity_id": number, "value": orig}, blocking=True
            )
        except Exception as err:  # noqa: BLE001 - a többi szelep visszaállítása menjen tovább
            _LOGGER.warning(
                "%s: a kalibráció-szám (%s) visszaállítása nem sikerült (%s); állítsd vissza kézzel %+g °C-ra",
                valve_id,
                number,
                err if str(err) else type(err).__name__,
                orig,
            )
        else:
            trvlog.info(
                True,
                "%s: az integráció törlése: a kalibráció-szám (%s) visszaállítva %+g -> %+g °C",
                valve_id,
                number,
                current,
                orig,
            )


class Calibrator:
    """A vezérlőhöz tartozó kalibrációs logika: mintavétel, döntés, módosítás, ellenőrzés."""

    def __init__(self, ctl: "BoilerController") -> None:
        self.ctl = ctl
        self.cal: dict[str, ValveCal] = {}
        self._ent: dict[str, dict[str, Any]] = {}
        self._last_global = 0.0
        self._boiler_idle_since: float | None = None
        self._issue_rooms: dict[str, str] = {}
        # 2.16.1: a szelepek közti rövid szünet után azonnali újraértékelés (ne a következő percet kelljen kivárni)
        self._follow_unsub: Any = None
        self._follow_due = 0.0

    # ------------------------------------------------------------------ mentés / betöltés
    def load(self, raw: Any, valves: set[str], now_ts: float) -> None:
        self.cal = {}
        if isinstance(raw, dict):
            for valve_id, rec in raw.items():
                if valve_id not in valves:
                    continue  # már nem beállított szelep
                cal = ValveCal.from_dict(rec, now_ts)
                if cal is not None:
                    self.cal[valve_id] = cal
        # a két szelep közti időköz újraindítás után sem nullázódik
        self._last_global = max((c.last_write for c in self.cal.values()), default=0.0)

    def to_dict(self) -> dict[str, Any]:
        return {vid: cal.to_dict() for vid, cal in self.cal.items() if cal.has_state()}

    def idle_to_dict(self, now_ts: float) -> dict[str, Any]:
        """A "kihűlt a radiátor" számlálók. Egy beállítás mentése újratölti az integrációt; ha ilyenkor a
        számlálók nulláról indulnának, minden mentés után újra kellene várni a csendes időt."""
        return {
            "saved": now_ts,
            "boiler": self._boiler_idle_since,
            "valves": {vid: cal.idle_since for vid, cal in self.cal.items() if cal.idle_since is not None},
        }

    def load_idle(self, raw: Any, valves: set[str], now_ts: float) -> None:
        """A csendes idő számlálóinak visszatöltése. Csak rövid leállás (újratöltés) után hihető: a HA
        hosszabb kiesése alatt a radiátor felmelegedhetett, ezért akkor a számlálók újraindulnak. Ha a
        szelep vagy a kazán most fűt, a következő kör úgyis törli őket."""
        if not isinstance(raw, dict):
            return
        saved = _num(raw.get("saved"))
        if saved is None or not 0 <= now_ts - saved <= CAL_IDLE_KEEP_SECONDS:
            return
        boiler = _num(raw.get("boiler"))
        if boiler is not None and 0 < boiler <= now_ts:
            self._boiler_idle_since = boiler
        entries = raw.get("valves")
        for valve_id, since in (entries.items() if isinstance(entries, dict) else ()):
            value = _num(since)
            if valve_id in valves and value is not None and 0 < value <= now_ts:
                self.cal.setdefault(valve_id, ValveCal()).idle_since = value

    def _save_later(self) -> None:
        self.ctl._delay_save(60)

    # ------------------------------------------------------------------ belépési pont
    async def async_run(self, statuses: "list[RoomStatus]", allow: bool, now_ts: float) -> None:
        """Egy kiértékelési kör: csendes idő követése, majd szelepenként a kalibráció."""
        for st in statuses:
            st.calibration = []
        try:
            self._track_boiler(now_ts)
            if not self.ctl.cal_enabled:
                for valve_id, room in list(self._issue_rooms.items()):
                    self._sync_issue(valve_id, room, False)
                return
            for st in statuses:
                for valve_id in st.valves:
                    cal = self.cal.setdefault(valve_id, ValveCal())
                    try:
                        if not st.calibrate:
                            self._stop(cal, "off")
                            self._sync_issue(valve_id, st.name, False)
                        else:
                            await self._async_valve(st, valve_id, cal, allow, now_ts)
                    except Exception as err:  # noqa: BLE001 - a kalibráció hibája nem állíthatja le a fűtést
                        self._stop(cal, "error")
                        if now_ts - cal.err_logged > 1800:
                            cal.err_logged = now_ts
                            _LOGGER.exception("%s: váratlan hiba a szelep kalibrációjában: %s", valve_id, err)
                    st.calibration.append(self._summary(valve_id, cal, now_ts, st.bias_for(valve_id)))
                    self._trace(st, valve_id, cal, now_ts)
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Váratlan hiba a kalibrációban: %s", err)

    # ------------------------------------------------------------------ csendes idő
    def _track_boiler(self, now_ts: float) -> None:
        """Mióta nem fűt a kazán (kikapcsolt, vagy bekapcsolt, de tétlen)."""
        boiler = self.ctl.hass.states.get(self.ctl.boiler)
        if boiler is None or boiler.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            self._boiler_idle_since = None
            return
        action = boiler.attributes.get("hvac_action")
        idle = boiler.state == "off" or action in ("idle", "off")
        if not idle:
            self._boiler_idle_since = None
        elif self._boiler_idle_since is None:
            self._boiler_idle_since = now_ts

    def _track_idle(self, cal: ValveCal, valve_id: str, state: Any, now_ts: float) -> None:
        """Mióta nem nyitott a szelep (kikapcsolt, vagy a saját jelentése szerint tétlen).

        2.19.4: ha a szelepnek van motor-pozíció szenzora, az dönt (0 = zárva): a szelep "nem fűt" jelentése a Meross LAN
        változatától és beállításától függően nem a motor állása (a felhasználónál a 37 %-ra nyitott szelep is "nem fűt"-et
        jelentett), és így a mérés meleg radiátor mellett is elindulhatott. Ha a "Patch hvacaction" kapcsoló be van
        kapcsolva, a jelentés a cél és a mérés összevetése: arra nem épít (ilyenkor csak a kazán csendes ideje számít)."""
        motor = self.ctl._valve_motor(valve_id, now_ts) if state is not None else None
        if state is None:
            quiet = False
        elif motor is not None:
            quiet = motor <= 0
        elif state.state == "off":
            quiet = True
        else:
            quiet = state.attributes.get("hvac_action") in ("idle", "off") and not self.ctl._valve_action_patched(
                valve_id, now_ts
            )
        if not quiet:
            cal.idle_since = None
        elif cal.idle_since is None:
            cal.idle_since = now_ts

    def _quiet(self, cal: ValveCal, now_ts: float) -> bool:
        """A radiátor kihűlt: a kazán vagy a szelep elég régóta nem fűt."""
        if self._boiler_idle_since is not None and now_ts - self._boiler_idle_since >= CAL_QUIET_SECONDS:
            return True
        return cal.idle_since is not None and now_ts - cal.idle_since >= CAL_QUIET_SECONDS

    # ------------------------------------------------------------------ entitások
    def _entities(self, valve_id: str, now_ts: float) -> dict[str, Any]:
        """A szelep kalibráció szám-entitása és (ha van) a külső követés választója."""
        info = self._ent.get(valve_id)
        if info is not None:
            retry = CAL_DISCOVERY_RETRY if info["number"] is None else 3600
            if now_ts - info["ts"] < retry:
                return info
        info = {**discover_entities(self.ctl.hass, valve_id), "ts": now_ts}
        self._ent[valve_id] = info
        return info

    def describe_valve(self, valve_id: str, now_ts: float) -> str:
        """Rövid leírás az induló naplósorhoz: melyik szám-entitást használja a szelephez (és mi az értéke), mihez
        volt a szelep utoljára igazítva. Ebből látszik, ha a plugin nem talál használható entitást."""
        info = self._entities(valve_id, now_ts)
        number = info["number"]
        if number is None:
            return trvlog.state_text("no_entity", info["reason"])
        state = self.ctl.hass.states.get(number)
        value = None if state is None else _num(state.state)
        cal = self.cal.get(valve_id)
        parts = [f"kalibráció-szám: {number} (most " + ("?" if value is None else f"{value:+g}") + " °C"
                 + (f", eredeti {cal.orig:+g} °C" if cal is not None and cal.orig is not None else "") + ")"]
        if cal is not None and cal.target is not None:
            parts.append(
                f"utoljára {trvlog.signed(_ui(cal.target))} °C eltoláshoz volt igazítva"
                + ("" if cal.aligned else " (még nem igazolta mérés)")
            )
        elif cal is not None and cal.legacy:
            parts.append("a korábbi igazítás nincs rögzítve, az első eltolás-váltásnál becsüli")
        else:
            parts.append("a szelep igazítása még nem ismert (az első módosítás becslés, a csendes mérés pontosítja)")
        if cal is not None and cal.suspended_until > now_ts:
            parts.append(
                f"FELFÜGGESZTVE még {trvlog.num((cal.suspended_until - now_ts) / 86400)} napig "
                "(hatástalan módosítások miatt; a Javítások között is látszik; feloldja a TRV eltolás átállítása vagy a "
                "reset_calibration szolgáltatás)"
            )
        return "; ".join(parts)

    def _tracker_active(self, info: dict[str, Any]) -> bool:
        """A Meross LAN külső hőmérőt követ (maga állítja a kalibrációt): ahhoz nem nyúlunk."""
        tracker = info.get("tracker")
        if not tracker:
            return False
        state = self.ctl.hass.states.get(tracker)
        if state is None:
            return False
        return str(state.state).lower() not in _NOT_TRACKING

    @staticmethod
    def _limits(state: Any) -> tuple[float, float, float] | None:
        """(min, max, lépésköz) a szám-entitás állapotából; None, ha nem hihető kalibráció-tartomány."""
        low = _num(state.attributes.get("min"))
        high = _num(state.attributes.get("max"))
        step = _num(state.attributes.get("step"))
        if low is None or high is None or high <= low:
            low, high = DEFAULT_NUMBER_MIN, DEFAULT_NUMBER_MAX
        if step is None or step <= 0:
            step = DEFAULT_NUMBER_STEP
        if high - low > CAL_MAX_RANGE:
            return None
        return low, high, step

    # ------------------------------------------------------------------ állapot / összegzés
    @staticmethod
    def _set(cal: ValveCal, status: str, reason: str | None = None) -> None:
        cal.status, cal.reason = status, reason

    def _stop(self, cal: ValveCal, status: str, reason: str | None = None, *, clear: bool = True) -> None:
        """A kör véget ér ezzel az állapottal; a gyűjtött minták (alapból) eldobódnak."""
        if clear:
            cal.samples.clear()
        self._set(cal, status, reason)

    def _summary(self, valve_id: str, cal: ValveCal, now_ts: float, bias: float = 0.0) -> dict[str, Any]:
        return {
            "valve": valve_id,
            "status": cal.status,
            "reason": cal.reason,
            "offset": cal.offset,
            "original_offset": cal.orig,
            # szoba hőmérő - szelep mérése, és a kívánt érték (a beállított eltolás ellentettje: ennyivel kell a szelepnek
            # hidegebbet mutatnia a szoba hőmérőjénél; a mínusz eltolású szobánál pozitív)
            "difference": None if cal.last_diff is None else round(cal.last_diff, 1),
            "target_difference": bias,
            # 2.18: a szelep TRV eltolása (előjelesen): az egyedi érték, ennek hiányában a szobáé
            "trv_offset": _ui(bias),
            "samples": len(cal.samples),
            "last_adjusted": _iso(cal.last_adjusted),
            "proposed_offset": cal.proposed,
            "suspended_until": _iso(cal.suspended_until) if cal.suspended_until > now_ts else None,
            # 2.15: az eltolás, amihez a szelepet utoljára igazította (2.17: a beállítással azonos, előjeles alakban), és hogy
            # mérés igazolta-e
            "aligned_to": _ui(cal.target),
            "verified": cal.aligned,
            # 2.19: az utolsó lezárt mérés és az utolsó rendben talált mérés ideje (fűtési időben ritkán jut méréshez: ebből
            # látszik, mikor mért utoljára), a hibapontok száma és a felfüggesztés oka
            "last_measured": _iso(cal.last_measured),
            "last_ok": _iso(cal.last_ok),
            "strikes": cal.strikes,
            "suspend_reason": cal.susp_why if cal.suspended_until > now_ts else None,
        }

    # az eredmény-jellegű állapotok azonnal kerülnek a naplóba; a "vár / mintavétel" jellegűek ritkábban
    _TRACE_NOW = frozenset({"ok", "proposed", "failed", "suspended", "limit", "implausible"})

    def _trace(self, st: "RoomStatus", valve_id: str, cal: ValveCal, now_ts: float) -> None:
        """A szelep kalibrációs állapotának változása a TRV-naplóba: miért vár, mit mért, mit tervez.

        Csak változáskor ír. Az eredmény-jellegű állapotok (rendben, hiba, javaslat, felfüggesztés, határ)
        azonnal; a többi (vár, mintavétel, ellenőrzés) szelepenként legfeljebb `TRV_LOG_STATE_MIN_INTERVAL`
        másodpercenként, hogy a villogó állapotok ne árasszák el a naplót. A hiba itt sosem szökhet ki.
        """
        try:
            key = (cal.status, cal.reason)
            if key == cal.traced:
                return
            if (
                cal.status not in self._TRACE_NOW
                and cal.traced is not None
                and now_ts - cal.traced_ts < TRV_LOG_STATE_MIN_INTERVAL
            ):
                return
            cal.traced, cal.traced_ts = key, now_ts
            self.ctl._tlog(
                "%s: kalibráció: %s%s",
                self.ctl._valve_label(valve_id),
                trvlog.state_text(cal.status, cal.reason),
                self._trace_context(st, valve_id, cal, now_ts),
            )
        except Exception as err:  # noqa: BLE001 - a napló hibája nem állíthatja le a kalibrációt
            _LOGGER.debug("%s: a TRV-napló sora nem készült el: %s", valve_id, err)

    def _trace_context(self, st: "RoomStatus", valve_id: str, cal: ValveCal, now_ts: float) -> str:
        """A naplósor kiegészítése: eredménynél a mért eltérés; egyébként a kívánt eltolás és amihez a szelep eddig
        igazítva volt (ebből látszik, hogy az eltolás átállítása még nem érvényesült), kihűlésnél a hátralévő idő."""
        parts: list[str] = []
        if cal.status == "ok":
            if cal.last_diff is not None:
                parts.append(f"a szelep mérése {self._diff_text(cal.last_diff, st.bias_for(valve_id))}")
        elif cal.status in ("waiting", "sampling", "verifying", "proposed", "limit", "implausible", "suspended", "failed"):
            parts.append(f"kívánt TRV eltolás: {trvlog.signed(st.offset_for(valve_id))} °C")
            if cal.target is not None and abs(cal.target - st.bias_for(valve_id)) >= CAL_BIAS_MIN_SHIFT:
                parts.append(
                    f"a szelep eddig {trvlog.signed(_ui(cal.target))} °C-hoz volt igazítva" + (" (becsült)" if cal.guessed else "")
                )
            elif cal.target is None and cal.status == "waiting" and cal.reason == "not_quiet":
                parts.append("még nem ismert, mihez volt igazítva a szelep, ezért az első igazítás kihűlt radiátort vár")
        if cal.reason == "cooling" and cal.drift is not None and math.isfinite(cal.drift):
            parts.append(
                f"a mért eltérés óránként {abs(cal.drift):.1f} °C-ot változik, {CAL_MAX_DRIFT:g} °C/óra alatt mér"
            )
        if cal.status == "proposed" and cal.proposed is not None:
            parts.append(f"javasolt kalibráció: {cal.proposed:+g} °C")
        if cal.status == "waiting" and cal.reason in ("interval", "daily_limit", "spacing") and cal.wait_until > now_ts:
            parts.append(f"kb. {trvlog.duration(cal.wait_until - now_ts)} múlva próbálja újra")
        if cal.status == "verifying" and cal.reason == "retest" and cal.wait_until > now_ts:
            parts.append(f"kb. {trvlog.duration(cal.wait_until - now_ts)} múlva mér újra")
        if cal.status == "waiting" and cal.reason == "not_quiet":
            ages = [
                now_ts - since
                for since in (self._boiler_idle_since, cal.idle_since)
                if since is not None
            ]
            if ages:
                parts.append(f"még kb. {max(CAL_QUIET_SECONDS - max(ages), 0) / 60:.0f} perc")
        return " – " + "; ".join(parts) if parts else ""

    def _sync_issue(self, valve_id: str, room: str, active: bool, seconds: float | None = None) -> None:
        """`seconds`: a felfüggesztés (hátralévő) hossza; 2.19-től fokozatos (1, 3, 7 nap), ezért az üzenet ezt mutatja."""
        days = CAL_SUSPEND_SECONDS // 86400 if seconds is None else max(math.ceil(seconds / 86400 - 1e-6), 1)
        self.ctl._sync_issue(
            f"calibration_suspended_{self.ctl.entry_id}_{valve_id}",
            active,
            "calibration_suspended",
            {"room": room, "valve": valve_id, "days": f"{days}"},
            message=f"A szelep kalibrációja felfüggesztve: {valve_id} ({room})",
        )
        if active:
            self._issue_rooms[valve_id] = room
        else:
            self._issue_rooms.pop(valve_id, None)

    # ------------------------------------------------------------------ egy szelep
    async def _async_valve(
        self, st: "RoomStatus", valve_id: str, cal: ValveCal, allow: bool, now_ts: float
    ) -> None:
        ctl = self.ctl
        state = ctl.hass.states.get(valve_id)
        valid = state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        self._track_idle(cal, valve_id, state if valid else None, now_ts)
        self._sync_issue(valve_id, st.name, cal.suspended_until > now_ts, cal.suspended_until - now_ts)
        cal.proposed = None
        cal.drift = None
        if not valid:
            return self._stop(cal, "unavailable")

        info = self._entities(valve_id, now_ts)
        number = info["number"]
        if number is None:
            return self._stop(cal, "no_entity", info["reason"])
        num_state = ctl.hass.states.get(number)
        offset = (
            None
            if num_state is None or num_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            else _num(num_state.state)
        )
        if offset is None:
            return self._stop(cal, "unavailable", "number")
        cal.offset = offset
        limits = self._limits(num_state)
        if limits is None:
            return self._stop(cal, "no_entity", "range")
        low, high, step = limits

        if self._tracker_active(info):
            return self._stop(cal, "tracker")
        if not allow:
            return self._stop(cal, "waiting", "hold")  # indulás / leállás: még / már nem írunk
        if ctl.cal_dry_run and (cal.pending is not None or cal.revert is not None):
            return self._stop(cal, "waiting", "dry_run")  # próbaüzemben semmit nem módosítunk

        # 1) félbehagyott visszaállítás folytatása (a módosítás hatástalan volt)
        if cal.revert is not None and await self._async_continue_revert(st, valve_id, cal, number, offset, now_ts):
            return

        # 2) felfüggesztés. 2.19: ha a felhasználó a felfüggesztés óta átállította a szelep TRV eltolását, a felfüggesztés
        # feloldódik (az a felhasználó kérése, nem szabályozási kör; korábban a felfüggesztett szelep az új eltolást sem
        # kapta meg). A lejárat után a hibapontok nullázódnak (korábban egyetlen újabb hiba ismét egy hétre felfüggesztett).
        if cal.suspended_until:
            early = now_ts < cal.suspended_until
            if early and not self._bias_changed_since_suspend(cal, st, valve_id):
                return self._stop(cal, "suspended")
            cal.suspended_until = 0.0
            cal.strikes = 0
            if early:
                cal.susp_level = 0
                cal.blind_hold_until = 0.0
                ctl._tlog(
                    "%s: a TRV eltolás megváltozott (%s °C), a kalibráció felfüggesztése feloldva",
                    ctl._valve_label(valve_id),
                    trvlog.signed(st.offset_for(valve_id)),
                )
            cal.susp_bias = cal.susp_why = None
            self._sync_issue(valve_id, st.name, False)
            self._save_later()

        # 3) a függő módosítás egyeztetése a szám-entitás tényleges állapotával
        verdict = self._reconcile(st, valve_id, cal, number, offset, now_ts)
        if verdict == "wait":
            return self._stop(cal, "verifying", "confirm", clear=False)
        if verdict == "lost":
            return self._stop(cal, "waiting", "unsent")  # a parancs el sem ment (leállás): nem az eszköz hibája
        if verdict == "failed":
            suspended = self._add_strike(st, valve_id, cal, now_ts, "rejected")
            return self._stop(cal, "suspended" if suspended else "failed", None if suspended else "rejected")
        if verdict == "external":
            # 2.16.1: nem várunk egy kört: a becslés (vagy a mérés) ugyanebben a körben indulhat
            self._set(cal, "waiting", "external")

        # 3a) 2.14 előtti állomány: a rögzített igazítás ismeretlen, egyszer becsüljük
        self._adopt_legacy(cal, offset)

        # 3b) a szoba eltolását közben megváltoztatták: a különbséget mérés nélkül, azonnal alkalmazzuk
        if await self._async_retarget(st, valve_id, cal, number, offset, (low, high, step), now_ts):
            return

        # 3c) 2.19: az első sikertelen ellenőrzés után csak később mér újra (más hőállapotban), addig nem dönt
        if cal.pending is not None and cal.pending.get("fails") and now_ts < (cal.pending.get("retest") or 0.0):
            cal.wait_until = cal.pending["retest"]
            return self._stop(cal, "verifying", "retest")

        # 4) mérhetünk-e most?
        reason, ref, reading = self._gate(st, valve_id, state, cal, now_ts)
        if reason is not None:
            # 2.16.1: a becslés nem mérésre épül, ezért szinte minden okból indulhat, ami a mérést most akadályozza (nem csak a
            # "nem hűlt ki" miatt): fűtési időben a szoba hőmérséklete gyakran gyorsan változik, indulás után a szelep még nem
            # jelent hőmérsékletet, a szoba hőmérője elavulhat. Szoba hőmérő nélkül az eltolásnak nincs mihez viszonyulnia.
            # Az újramérésre váró szelepnél (egy mérés nemrég lezárult) nem becsül: egy "képtelenül távol" vagy "határon álló"
            # eredményt a becslés nem írhat felül.
            if (
                reason != "recheck"
                and (reason != "no_reference" or st.temp_sensor)
                and await self._async_blind(st, valve_id, cal, number, offset, (low, high, step), now_ts)
            ):
                return
            if reason == "recheck":
                # a lezárt mérés eredménye (ok / implausible / limit) látszik az újramérésig
                if cal.status in ("ok", "implausible", "limit"):
                    cal.samples.clear()
                    return
                return self._stop(cal, "ok", reason)
            return self._stop(cal, "verifying" if cal.pending and reason == "settling" else "waiting", reason)

        self._sample(cal, ref, reading, offset, now_ts)
        if len(cal.samples) < CAL_MIN_SAMPLES:
            return self._set(cal, "verifying" if cal.pending else "sampling", "samples")
        recent = cal.samples[-CAL_MIN_SAMPLES:]
        diffs = [s[1] for s in recent]
        rooms = [s[3] for s in recent]
        waiting = "verifying" if cal.pending else "sampling"
        if max(rooms) - min(rooms) > CAL_MAX_ROOM_SPREAD:
            return self._set(cal, waiting, "unstable")
        # 2.16.2: a radiátor kihűlését a szelep mérésének csúszása dönti el, nem egy rögzített várakozás: amíg az eltérés
        # (szoba - szelep) érdemben változik, a radiátor még hűl, és a mérés a hátralévő hűlési többletet is tartalmazná.
        # A gyorsan hűlő radiátornál ez hamarabb teljesül, a lassúnál később. Fűtési időben ez a várakozás az eltolás
        # átállítását sem tarthatja fel: a még hűlő radiátor ugyanolyan, mint a kihűlésre váró (becslés indulhat).
        cal.drift = drift_per_hour(recent)
        if abs(cal.drift) > CAL_MAX_DRIFT:
            if await self._async_blind(st, valve_id, cal, number, offset, (low, high, step), now_ts):
                return
            return self._set(cal, waiting, "cooling")
        if max(diffs) - min(diffs) > CAL_MAX_SPREAD:
            return self._set(cal, waiting, "unstable")
        med = median(diffs)
        cal.last_diff = round(med, 2)
        cal.last_measured = now_ts

        # 5) a legutóbbi módosítás hatásának ellenőrzése
        pend = cal.pending
        if pend is not None:
            if pend.get("judge", True):
                # Hatásos, ha a kért változtatásnak legalább a fele megjelent a mérésben. Egy 1 °C-nál
                # kisebb változtatás (tartomány- vagy összhatár miatt levágott módosítás) a mérési
                # zajtól nem különböztethető meg, azt nem ítéljük meg.
                applied = pend["to"] - pend["from"]
                effect = (pend["diff"] - med) / applied if applied else 1.0  # a kért változás mekkora része látszik (1 = mind)
                improved = abs(applied) < CAL_JUDGE_MIN or effect >= 0.5
                if not improved:
                    if effect > -0.5 and not pend.get("fails"):
                        # 2.19: az első sikertelen ellenőrzés még nem hibapont. A két mérés (előtte, utána) más hőállapotban
                        # készül: ha a szelep és a szoba természetes különbsége közben elmozdult (hidegebb éjszaka, hideg
                        # fal), a jó módosítás is hatástalannak látszik. Később (más csendes időben) újra mér. Ha a mérés
                        # kifejezetten romlott (a hatás a kért változás felénél is nagyobb, de ellenkező irányú: az eszköz
                        # fordítva alkalmazza), nem vár: azonnal visszaállít, mint eddig.
                        pend["fails"] = 1
                        pend["retest"] = now_ts + CAL_RETEST_SECONDS
                        cal.samples.clear()
                        cal.wait_until = pend["retest"]
                        self._save_later()
                        ctl._tlog(
                            "%s: a kalibráció módosítása (%+g -> %+g °C) az első ellenőrzésnél nem látszott a mérésben "
                            "(előtte %.1f, utána %.1f °C eltérés); nem állítom vissza, %s múlva újra mérek",
                            ctl._valve_label(valve_id),
                            pend["from"],
                            pend["to"],
                            pend["diff"],
                            med,
                            trvlog.duration(CAL_RETEST_SECONDS),
                        )
                        return self._set(cal, "verifying", "retest")
                    return await self._async_ineffective(st, valve_id, cal, number, pend, med, now_ts)
                cal.strikes = 0
                cal.susp_level = 0  # igazoltan hatásos módosítás: a felfüggesztés fokozata is visszaáll
            # Az eltolás-váltásnak nincs "előtte" mérése (a felhasználó kérte, nem a szabályozás): nem
            # ítéljük meg, nem számít hibapontnak. Ha a szelep nem követi, az alábbi döntés újra módosít,
            # és az már megítélt módosítás.
            cal.pending = None
            self._save_later()

        # 6) döntés: a szelep mérése a szoba hőmérője mínusz az eltolás legyen (eltolás nélkül: a szoba hőmérője)
        bias = st.bias_for(valve_id)
        res = med - bias  # a hátralévő korrekció: pozitív, ha a szelep mérését emelni kell
        # Az igazolt szelepnél széles a tűrés (nem ír feleslegesen); amíg egy mérés nem igazolta az igazítást (első
        # beállítás, módosítás, becslés után), szűk, hogy a 0,5 °C-os eltolás ne vesszen el a tűrésben.
        # 2.19: a még nem igazolt szelep egy lépésnyi finomítása után is a széles tűrés dönt: a szűk tűrésnél a ±0,5 °C-os
        # mérési bizonytalanság naponta többször oda-vissza léptethette a szelepet.
        verified = cal.aligned and cal.target is not None
        tolerance = CAL_THRESHOLD if verified or cal.fine_done else CAL_FIRST_THRESHOLD
        if abs(res) < tolerance:
            cal.strikes = 0
            cal.fine_done = False
            self._remember_target(cal, bias, offset, verified=True)
            return self._done(cal, "ok", None, now_ts, healthy=True, bias=bias)
        if abs(res) > CAL_MAX_DIFF:
            return self._done(cal, "implausible", None, now_ts, bias=bias)
        new = plan_offset(res, offset, cal.orig, low, high, step)
        if new is None:
            return self._done(cal, "limit", None, now_ts, bias=bias)
        wait = self._rate_wait(cal, now_ts)
        if wait is not None:
            return self._set(cal, "waiting", wait)
        if ctl._cmd_blocked(number):
            return self._set(cal, "waiting", "backoff")
        if ctl.cal_dry_run:
            return self._propose(st, valve_id, cal, offset, new, med, now_ts)
        await self._async_write(valve_id, cal, number, offset, new, med, now_ts, bias)
        if cal.pending is not None and cal.pending.get("sent"):
            cal.fine_done = not verified and abs(new - offset) <= step + 1e-9

    def _done(
        self, cal: ValveCal, status: str, reason: str | None, now_ts: float, *, healthy: bool = False, bias: float | None = None
    ) -> None:
        """A mérés lezárult; egy ideig nem mér újra (hacsak a kívánt eltolást közben meg nem változtatták)."""
        if healthy:
            cal.last_ok = now_ts
        cal.recheck_until = now_ts + CAL_RECHECK_SECONDS
        cal.recheck_bias = bias
        self._stop(cal, status, reason)

    # ------------------------------------------------------------------ kapuk és mintavétel
    def _gate(
        self, st: "RoomStatus", valve_id: str, state: Any, cal: ValveCal, now_ts: float
    ) -> tuple[str | None, float, float]:
        """(ok, szoba hőmérő, szelep mérése): az ok None, ha most mérhetünk, különben a kapu kódja."""
        if now_ts < cal.recheck_until and cal.pending is None and not self._bias_moved(cal, st, valve_id):
            return "recheck", 0.0, 0.0
        if not st.temp_sensor:
            return "no_reference", 0.0, 0.0
        if st.sensor_bad:
            return "unreliable", 0.0, 0.0  # képtelen / ugráló szoba hőmérő: nem lehet referencia
        ref, stale = self.ctl._read_sensor(st.temp_sensor)
        if ref is None:
            return ("stale" if stale else "no_reference"), 0.0, 0.0
        if not CAL_READING_MIN <= ref <= CAL_READING_MAX:
            return "no_reference", 0.0, 0.0
        if st.window_open or st.window_open_since is not None:
            return "window", 0.0, 0.0
        reading = self._reading(state)
        if reading is None:
            return "no_reading", 0.0, 0.0
        if valve_id in self.ctl._boosts:
            return "boost", 0.0, 0.0
        if st.trend is not None and abs(st.trend) > CAL_MAX_TREND:
            return "trend", 0.0, 0.0
        if not self._quiet(cal, now_ts):
            return "not_quiet", 0.0, 0.0
        if now_ts < cal.settle_until:
            return "settling", 0.0, 0.0
        return None, ref, reading

    @staticmethod
    def _bias_moved(cal: ValveCal, st: "RoomStatus", valve_id: str) -> bool:
        """A kívánt eltolást a lezárt mérés óta megváltoztatták: az újramérés ideje nem számít, a mérés a következő csendes
        időben azonnal újrafuthat (különben egy "képtelenül távol" vagy "határon álló" eredmény után a felhasználó új
        eltolása 6 órát várna)."""
        return cal.recheck_bias is not None and abs(st.bias_for(valve_id) - cal.recheck_bias) >= CAL_BIAS_MIN_SHIFT

    @staticmethod
    def _reading(state: Any) -> float | None:
        value = _num(state.attributes.get("current_temperature"))
        if value is None or not CAL_READING_MIN <= value <= CAL_READING_MAX:
            return None
        return value

    @staticmethod
    def _sample(cal: ValveCal, ref: float, reading: float, offset: float, now_ts: float) -> None:
        if cal.samples and abs(cal.samples[-1][2] - offset) > _SAME:
            cal.samples.clear()  # közben megváltozott a kalibráció: a régi minták nem érvényesek
        cal.samples = [s for s in cal.samples if now_ts - s[0] <= CAL_SAMPLE_MAX_AGE]
        if now_ts >= cal.next_sample:
            cal.samples.append((now_ts, ref - reading, offset, ref))
            cal.samples = cal.samples[-CAL_MAX_SAMPLES:]
            cal.next_sample = now_ts + CAL_SAMPLE_SECONDS

    def _rate_wait(self, cal: ValveCal, now_ts: float, *, ignore_interval: bool = False) -> str | None:
        """None, ha most módosíthatunk; különben az ok kódja (és `cal.wait_until`: mikorra enyhül a korlát).

        Az eltolás szándékos megváltoztatása (ignore_interval) nem várja meg a két módosítás közti időközt: az nem
        szabályozási kör, hanem a felhasználó kérése. Neki a napi keret is nagyobb (`CAL_MAX_PER_DAY_USER`): a
        tesztelés közben gyorsan egymás után kért váltások ne fogyasszák el a keretet. A szelepek közti szünet
        mindkettőre érvényes, de a felhasználó kérésénél rövid (`CAL_USER_SPACING`, 2.16.1): 6 szelepnél az 5 perces
        szünet az utolsó szelepet 25 percig várakoztatta, és a felhasználó egyetlen szelepet figyelve semmit nem látott."""
        cal.wait_until = 0.0
        if not ignore_interval and now_ts - cal.last_write < CAL_MIN_INTERVAL:
            cal.wait_until = cal.last_write + CAL_MIN_INTERVAL
            return "interval"
        limit = CAL_MAX_PER_DAY_USER if ignore_interval else CAL_MAX_PER_DAY
        recent = sorted(t for t in cal.writes if now_ts - t < 86400)
        if len(recent) >= limit:
            cal.wait_until = recent[len(recent) - limit] + 86400  # amikor a legrégebbi még számító módosítás kiesik
            return "daily_limit"
        spacing = CAL_USER_SPACING if ignore_interval else CAL_GLOBAL_SPACING
        if now_ts - self._last_global < spacing:
            cal.wait_until = self._last_global + spacing
            return "spacing"
        return None

    def _schedule_follow(self, until_ts: float, now_ts: float) -> None:
        """A szelepek közti rövid szünet leteltekor azonnali újraértékelés: a sorban várakozó szelepek másodpercek alatt
        sorra kerülnek, nem a következő egyperces kört várják (6 szelepnél ez percekkel rövidebb)."""
        due = until_ts + 1.0
        if self._follow_unsub is not None and self._follow_due <= due + 0.5:
            return  # egy korábbi (vagy ugyanekkora) időzítő már vár
        self._cancel_follow()
        self._follow_due = due
        self._follow_unsub = async_call_later(self.ctl.hass, max(due - now_ts, 1.0), self._handle_follow)

    async def _handle_follow(self, _now: Any) -> None:
        self._follow_unsub = None
        self._follow_due = 0.0
        await self.ctl.async_evaluate()

    def _cancel_follow(self) -> None:
        if self._follow_unsub is not None:
            self._follow_unsub()
        self._follow_unsub = None
        self._follow_due = 0.0

    def async_stop(self) -> None:
        """A vezérlő leáll (vagy újratöltődik): a függő követő időzítő nem futhat tovább."""
        self._cancel_follow()

    # ------------------------------------------------------------------ módosítás
    def _reconcile(
        self, st: "RoomStatus", valve_id: str, cal: ValveCal, number: str, offset: float, now_ts: float
    ) -> str:
        """A függő módosítás egyeztetése a szám-entitás tényleges értékével.

        none: nincs függő módosítás; confirmed: a szám megtartotta az új értéket (az ellenőrzés mehet);
        wait: még nem telt le a megerősítési idő; failed: a parancs elment, de a szám a régi értéken
        van (az eszköz elutasította); lost: a parancs el sem ment (a HA közben leállt); external: a
        felhasználó közben más értékre állította, és a szelep igazítása nem ismert.

        2.16.1: az eltolás-váltás függő rekordja a megerősítés után megszűnik: nincs mit megítélni, és fűtési időben
        (nincs csendes mérés) órákig, napokig függőben maradt volna. Ha a szám közben kézzel átállt, a rekord miatt a
        plugin "idegen módosításnak" vette, elfelejtette az igazítást, és a számolás helyett kihűlésre várt (fűtési
        időben ez soha nem jött el): az eltolás átállítása nem csinált semmit. Ha az utolsó módosítás megerősített volt
        (a szám az új értéken állt), a rögzített igazítás megmarad, és a kézi átállítást a `_async_retarget` számolja át.
        """
        pend = cal.pending
        if pend is None:
            return "none"
        if _near(offset, pend["to"]) or _near(offset, pend["from"]):
            if now_ts - pend["ts"] < CAL_CONFIRM_SECONDS:
                return "wait"  # a szám optimista: az elutasítás csak később látszik
            if _near(offset, pend["to"]):
                # az új mérésre a hubnak is időt kell hagyni (újraindítás után is a módosítás idejétől számít)
                cal.settle_until = max(cal.settle_until, pend["ts"] + CAL_SETTLE_SECONDS)
                if not pend.get("sent"):
                    # a parancs eljutott az eszközig, de a leállás miatt a vezérlő nem rögzíthette, mihez igazít: a
                    # lemezen a módosítás előtti állapot van, arra építeni (a szám kézi átállítását követő újraszámolás)
                    # a módosítást visszafordítaná
                    pend["sent"] = True
                    if pend.get("bias") is None:
                        cal.forget_target()
                    else:
                        self._remember_target(cal, pend["bias"], pend["to"])
                    cal.guessed = False
                    self._save_later()
                if not pend.get("done"):
                    pend["done"] = True
                    if pend.get("judge", True):
                        self._announce(st, valve_id, pend["from"], pend["to"], pend["diff"], "auto")
                    else:
                        self._announce(st, valve_id, pend["from"], pend["to"], None, "retarget")
                    self._save_later()
                if not pend.get("judge", True):
                    cal.pending = None  # az eltolás-váltás hatását nem ítéljük meg: a rekord feladata véget ért
                    cal.recheck_until = 0.0  # a következő csendes mérés ne várja ki az újramérés idejét
                    self._save_later()
                    return "none"
                return "confirmed"
            if pend.get("done"):
                # a szám megtartotta az új értéket, majd a régire állt vissza: késői visszaállás (vagy kézi átírás a
                # régi értékre). A rögzített igazítás megmarad: a `_async_retarget` számolja át és jelzi a visszaállást.
                cal.pending = None
                cal.samples.clear()
                self._save_later()
                return "none"
            cal.pending = None
            cal.samples.clear()
            cal.forget_target()  # a szelep nem a rögzített értéken van
            self._save_later()
            if not pend.get("sent"):
                return "lost"
            self.ctl._cmd_result(number, False)  # a parancs elment, de nem érvényesült
            return "failed"
        cal.pending = None
        cal.samples.clear()
        if pend.get("done") and cal.target is not None and cal.target_offset is not None:
            # az utolsó módosítás megerősített volt, a szelep igazítása ismert: a kézi átállítást az additivitás számolja át
            self._save_later()
            return "none"
        cal.forget_target()  # a felhasználó közben máshova állította, és nem tudjuk, mire volt akkor beállítva a szelep
        self._save_later()
        self.ctl._tlog(
            "%s: a kalibráció-számot közben átállították (%+g °C helyett %+g °C), a szelep igazítása ezért nem ismert; "
            "becsléssel, illetve a következő csendes méréssel igazítom",
            self.ctl._valve_label(valve_id),
            pend["to"],
            offset,
        )
        return "external"

    def _remember_target(self, cal: ValveCal, bias: float, offset: float, *, verified: bool = False) -> None:
        """Rögzíti, hogy a szelep ezzel az eltolással és ezzel a kalibrációval van beállítva (tartós).

        `verified`: mérés igazolta (rendben állapot); módosítás után még nem igazolt, a következő mérés szűk
        tűréssel ellenőrzi."""
        if verified:
            cal.guessed = False
        if cal.target != bias or cal.target_offset != offset or cal.aligned != verified:
            cal.target, cal.target_offset, cal.aligned = bias, offset, verified
            self._save_later()

    def _adopt_legacy(self, cal: ValveCal, offset: float) -> None:
        """A 2.14 előtti állományban nincs rögzítve, mihez volt igazítva a szelep, ezért az eltolás első
        megváltoztatása kihűlt radiátorra (órákig) várna. Egyszer, a frissítés után becsüljük: a plugin a szelep
        eredeti kalibrációját (`orig`) mozgatta, és a kalibráció additív, tehát az eredeti és a mostani érték
        különbsége az eddig alkalmazott eltolás. A becslés hibája legfeljebb a szelep és a szoba hőmérőjének
        saját eltérése; a becslésre épülő igazítás nincs igazolva, ezért a következő csendes mérés szűk
        tűréssel ellenőrzi és szükség esetén javítja."""
        if not cal.legacy:
            return
        cal.legacy = False
        self._save_later()
        if cal.target is not None or cal.orig is None:
            return
        anchor = cal.orig - offset
        if not -CAL_BIAS_MIN_SHIFT <= anchor <= CAL_GUESS_MAX:
            return  # nem hihető eltolás (pl. kézzel átállított kalibráció): marad a mérés
        cal.target = min(max(anchor, 0.0), TRV_OFFSET_MAX)
        cal.target_offset = offset
        cal.aligned = False
        cal.guessed = True

    async def _async_blind(
        self,
        st: "RoomStatus",
        valve_id: str,
        cal: ValveCal,
        number: str,
        offset: float,
        limits: tuple[float, float, float],
        now_ts: float,
    ) -> bool:
        """2.16: nem ismert, mihez van igazítva a szelep, és a radiátor nem hűlt ki (a mérés most nem indulhat):
        becsléssel azonnal teljesíti az eltolást, a pontosítást a következő csendes mérésre bízza.

        Fűtési időben a szelep sokat nyitva van, és a "kihűlt a radiátor" feltétel órákig, néha soha nem teljesül; a
        mérésre várva az eltolás átállítása nem csinál semmit. A becslés kiindulópontja: a plugin a szelep eredeti
        kalibrációját (`orig`) mozgatta, és a kalibráció additív, tehát az eredeti és a mostani érték különbsége az
        eddig alkalmazott eltolás; ha a plugin még nem módosította a szelepet, a mostani értéket tekintjük a szoba
        hőmérőjéhez igazítottnak. A becslés hibája legfeljebb a szelep és a szoba hőmérőjének saját eltérése. A becsült
        igazítás nincs igazolva, ezért a következő csendes mérés szűk tűréssel ellenőrzi és szükség esetén javítja.
        Csendes (kihűlt, nem csúszó) radiátornál nem fut: ott a mérés pontosabb, és percek alatt elindul; próbaüzemben sem
        (ott a mérés-alapú javaslat az érdekes). 2.16.2: a még hűlő (csúszó mérésű) radiátornál fut. A hibás eszközt nem
        terheli: a becsült módosítás sem marad el a figyelemből, az elutasított vagy visszaálló módosítás hibapontot ad,
        és a hibapontok felfüggesztéshez vezetnek.

        A becslés csak akkor marad meg, ha módosítás lett belőle; ha nincs mit módosítani, semmi nem változik.

        2.16.1: ha az eredeti és a mostani kalibráció különbsége nem hihető eltolás (például a számot kézzel messzire
        átállították), a mostani értéket tekintjük a 0 eltoláshoz igazítottnak, és az eltolást ehhez képest alkalmazzuk.
        Korábban ilyenkor a becslés elmaradt, és az eltolás átállítása a (fűtési időben soha nem érkező) mérésre várt.
        Ha a becslés szerint nincs mit módosítani, a napló megmondja, miért (különben a felhasználó azt látja, hogy az
        eltolás átállítása semmit nem csinált).
        Igaz, ha ebben a körben ez volt a teendő (a kör véget ér)."""
        if self.ctl.cal_dry_run or cal.target is not None or cal.pending is not None or cal.revert is not None:
            return False
        if now_ts < cal.blind_hold_until:
            # egy mérésből számolt módosítás hatástalannak bizonyult (a szelep nem használja a kalibrációt): a becslés nem
            # ítélhető meg, ezért egy ilyen eszközt nem terhelhet közvetlenül a visszaállítás után
            return False
        anchor, basis = 0.0, "current"
        # 2.17: az eltolás mindkét előjelű lehet, ezért a hihető igazítás is: az eredeti és a mostani érték különbsége a plugin
        # mozgatásának tekintendő akkor is, ha a számot felfelé mozdította (a szelep melegebbet mutat a szoba hőmérőjénél)
        if cal.orig is not None and -CAL_GUESS_MAX <= cal.orig - offset <= CAL_GUESS_MAX:
            anchor, basis = min(max(cal.orig - offset, -TRV_OFFSET_MAX), TRV_OFFSET_MAX), "orig"
        if abs(st.bias_for(valve_id) - anchor) < CAL_BIAS_MIN_SHIFT:
            self._note_blind(st, valve_id, cal, offset, anchor, basis)
            return False  # a becslés szerint a szelep már jó helyen van: nincs mit módosítani
        orig = cal.orig
        if basis == "current" and orig is not None:
            # a kalibráció-szám messze van az eredetitől (kézzel átállították): az új érték az új kiindulás, és a módosítás
            # megengedett távolságának (`CAL_MAX_TOTAL`) ablaka is ehhez igazodik; különben a számot az eredeti felé húzná vissza
            cal.orig = offset
        cal.target, cal.target_offset, cal.aligned, cal.guessed = anchor, offset, False, True
        if await self._async_retarget(st, valve_id, cal, number, offset, limits, now_ts):
            self._save_later()
            return True
        cal.forget_target()  # nem lett belőle módosítás: a becslés nem marad meg
        cal.orig = orig
        return False

    def _note_blind(
        self, st: "RoomStatus", valve_id: str, cal: ValveCal, offset: float, anchor: float, basis: str
    ) -> None:
        """A becslés szerint nincs mit módosítani: egyszer megmondja a naplóban, miért (és hogy mit tekint alapnak).

        Konfigurálatlan szobánál (nincs eltolás, a plugin még nem nyúlt a szelephez) nincs mit magyarázni."""
        if abs(st.bias_for(valve_id)) < CAL_BIAS_MIN_SHIFT and cal.orig is None:
            return
        key = (round(offset, 2), round(st.bias_for(valve_id), 2), round(anchor, 2), basis)
        if cal.blind_noted == key:
            return
        cal.blind_noted = key
        base = (
            f"az eredeti kalibráció {cal.orig:+g} °C, a mostani érték {offset:+g} °C, a kettő különbsége szerint"
            if basis == "orig" and cal.orig is not None
            else f"a mostani érték ({offset:+g} °C) a 0 eltolás alapja, ehhez képest"
        )
        self.ctl._tlog(
            "%s: a kalibrációt nem módosítom: %s a szelep %s °C eltoláshoz van igazítva, a kívánt eltolás %s °C. "
            "A becslést a következő csendes mérés ellenőrzi",
            self.ctl._valve_label(valve_id),
            base,
            trvlog.signed(_ui(anchor)),
            trvlog.signed(st.offset_for(valve_id)),
        )

    def _note_late_revert(
        self, st: "RoomStatus", valve_id: str, cal: ValveCal, offset: float, now_ts: float
    ) -> str | None:
        """Az utolsó módosítás után a szám a módosítás előtti értékre állt vissza (a 60 másodperces megerősítés után).

        A Meross LAN a számot az új értékre állítja be (optimista), és a hub következő jelentése írja felül: ha az
        eszköz nem fogadta el a módosítást, a régi érték percekkel később jön vissza. Ez ugyanaz, mint a megerősítési
        időn belüli elutasítás, ezért hibapont (két ilyen után a szelep felfüggesztődik: egy olyan eszközre, ami nem
        tartja meg a kalibrációt, nem írunk újra és újra), és a felhasználónak is jelezni kell, a figyelmeztetések
        között (a Naplók oldal alapnézetében látszik).

        Ha 24 órán belül másodszor áll vissza a szám, a szelep azonnal felfüggesztődik, akkor is, ha közben egy mérés
        rendben lévőnek találta (a mérés a visszaállás előtt készült, nem bizonyítja, hogy az eszköz megtartja az
        értéket): különben a "módosít, mérés rendben, visszaáll" kör naponta akár tucatszor megismétlődne.

        None, ha nem késői visszaállásról van szó; "reverted", ha igen; "suspended", ha a szelep emiatt felfüggesztődött."""
        before, written = cal.last_from, cal.target_offset
        if before is None or written is None or not _near(offset, before) or _near(before, written):
            return None
        minutes = (now_ts - cal.last_adjusted) / 60 if cal.last_adjusted else -1
        if not 0 <= minutes <= CAL_LATE_REVERT_SECONDS / 60:
            return None
        cal.last_from = None
        cal.late_reverts = [t for t in cal.late_reverts if now_ts - 86400 < t <= now_ts] + [now_ts]
        del cal.late_reverts[:-CAL_LATE_REVERTS_MAX]
        if len(cal.late_reverts) >= CAL_LATE_REVERTS_MAX:
            cal.strikes = max(cal.strikes, CAL_MAX_STRIKES - 1)  # ismétlődő visszaállás: a közbeeső rendes mérés nem számít
        self.ctl._tlog(
            "%s: a kalibráció-szám a módosítás (%+g -> %+g °C) után %d perccel visszaállt %+g °C-ra (az eszköz nem "
            "tartotta meg, vagy kézzel visszaállították)",
            self.ctl._valve_label(valve_id),
            before,
            written,
            round(minutes),
            offset,
        )
        if now_ts - cal.revert_logged > 1800:
            cal.revert_logged = now_ts
            _LOGGER.warning(
                "%s: a kalibráció-szám a módosítás (%+g -> %+g °C) után %d perccel visszaállt %+g °C-ra. Vagy az eszköz "
                "nem fogadta el az új értéket (a Meross LAN a számot az eszköz jelentése szerint frissíti), vagy kézzel "
                "visszaállították. Ha nem te voltál, a szelep nem tartja meg a kalibrációt: nézd meg a Meross LAN naplóját.",
                valve_id,
                before,
                written,
                round(minutes),
                offset,
            )
        if self._add_strike(st, valve_id, cal, now_ts, "reverted"):
            cal.forget_target()
            return "suspended"
        return "reverted"

    async def _async_retarget(
        self,
        st: "RoomStatus",
        valve_id: str,
        cal: ValveCal,
        number: str,
        offset: float,
        limits: tuple[float, float, float],
        now_ts: float,
    ) -> bool:
        """A szoba eltolását megváltoztatták: a szelep kalibrációját azonnal elmozdítja a különbséggel.

        Mérés nélkül is pontos, mert a kalibráció additív: ha a szelep az előző eltoláshoz volt
        beállítva (`cal.target`), és azóta senki nem nyúlt a számhoz (`cal.target_offset`), akkor az új
        eltoláshoz a kalibrációt pontosan az eltolások különbségével kell elmozdítani, a radiátor
        hőmérsékletétől függetlenül. Enélkül a váltás a kihűlt radiátorra várna (órákig), és a
        kalibráció tűrése (`CAL_THRESHOLD`) a 0,5 °C-os váltásokat el is nyelné. Ami így nem pontos
        (kerekítés, zaj), azt a következő csendes mérés a tűrésen belülre hozza.

        2.16: ha a számot közben átállították (kézzel, az alkalmazásból, másik automatika), az sem akadály: a
        kalibráció additív, ezért a szelep mostani igazítása a rögzítettből kiszámolható (ennyivel hidegebbet mutat
        a szelep, amennyivel a szám a rögzített érték alá ment). Korábban ilyenkor a plugin "idegen módosításnak"
        vette, és kihűlt radiátorra várt: fűtési időben ez órákig, akár soha nem jött el, vagyis az eltolás átállítása
        nem csinált semmit.

        Igaz, ha ebben a körben ez volt a teendő (a kör véget ér); hamis, ha nincs mit módosítani, vagy
        nem tudjuk, mire volt beállítva a szelep: akkor a szokásos, mérés-alapú döntés következik.
        """
        ctl = self.ctl
        if cal.target is None or cal.target_offset is None:
            return False
        if not _near(offset, cal.target_offset):
            moved = cal.target + (cal.target_offset - offset)
            if abs(moved) > CAL_TARGET_LIMIT:
                return False  # nem hihető igazítás: a mérés dönt
            late = self._note_late_revert(st, valve_id, cal, offset, now_ts)
            if late == "suspended":
                self._set(cal, "suspended")
                return True
            if late is None:
                ctl._tlog(
                    "%s: a kalibráció-számot közben átállították (%+g -> %+g °C); a szelep igazítása ennek megfelelően "
                    "%s °C-ról %s °C-ra módosult",
                    ctl._valve_label(valve_id),
                    cal.target_offset,
                    offset,
                    trvlog.signed(_ui(cal.target)),
                    trvlog.signed(_ui(moved)),
                )
            cal.target, cal.target_offset, cal.aligned = moved, offset, False
            self._save_later()
        shift = st.bias_for(valve_id) - cal.target  # pozitív: a szelepnek még hidegebbet kell mutatnia
        if abs(shift) < CAL_BIAS_MIN_SHIFT:
            return False
        low, high, step = limits
        new = plan_offset(-shift, offset, cal.orig, low, high, step)
        if new is None:
            return False  # határ vagy lépésköz miatt nincs mit módosítani: a csendes mérés dönt
        if ctl.cal_dry_run:
            self._propose(st, valve_id, cal, offset, new, None, now_ts, retarget_from=cal.target)
            return True
        wait = self._rate_wait(cal, now_ts, ignore_interval=True)
        if wait is not None:
            self._set(cal, "waiting", wait)
            if wait == "spacing":
                self._schedule_follow(cal.wait_until, now_ts)
            return True
        if ctl._cmd_blocked(number):
            self._set(cal, "waiting", "backoff")
            return True
        await self._async_write(
            valve_id, cal, number, offset, new, cal.last_diff or 0.0, now_ts, st.bias_for(valve_id), retarget_from=cal.target
        )
        return True

    def _announce(
        self, st: "RoomStatus", valve_id: str, frm: float, to: float, diff: float | None, reason: str
    ) -> None:
        """A megerősített módosítás naplózása és eseménye."""
        if reason == "auto" and diff is not None:
            why = f" (a szelep mérése {self._diff_text(diff, st.bias_for(valve_id))})"
        elif reason == "retarget":
            cal = self.cal.get(valve_id)
            note = "; a kiinduló érték becsült" if cal is not None and cal.guessed else ""
            why = f" (az új eltoláshoz igazítva: {trvlog.signed(st.offset_for(valve_id))} °C{note})"
        elif reason == "revert":
            why = " (visszaállítva: az előző módosítás nem hozta közelebb a szelepet a szoba hőmérőjéhez)"
        else:
            why = ""
        self.ctl._tlog(
            "%s: a szelep kalibrációja %+g -> %+g °C%s",
            self.ctl._valve_label(valve_id),
            frm,
            to,
            why,
        )
        self.ctl._emit(
            "valve_calibrated",
            st,
            valve=valve_id,
            from_offset=frm,
            to_offset=to,
            difference=None if diff is None else round(diff, 2),
            target_difference=st.bias_for(valve_id),
            trv_offset=st.offset_for(valve_id),
            dry_run=False,
            reason=reason,
        )

    @staticmethod
    def _diff_text(diff: float, bias: float = 0.0) -> str:
        if abs(diff) < 0.05:
            text = "megegyezik a szoba hőmérőjével"
        else:
            text = "%.1f °C-kal %s a szoba hőmérőjénél" % (abs(diff), "alacsonyabb" if diff > 0 else "magasabb")
        if bias > 0:
            text += ", a cél %.1f °C-kal alacsonyabb" % bias
        elif bias < 0:
            text += ", a cél %.1f °C-kal magasabb" % -bias
        return text

    def _propose(
        self,
        st: "RoomStatus",
        valve_id: str,
        cal: ValveCal,
        offset: float,
        new: float,
        med: float | None,
        now_ts: float,
        *,
        retarget_from: float | None = None,
    ) -> None:
        """Próbaüzem: csak jelzi, mit módosítana. Az eltolás megváltoztatása miatti javaslat (`retarget_from`
        az előző eltolás) nem mérésből jön, és azonnal jelzi magát, ha a javaslat megváltozott."""
        cal.proposed = new
        self._set(cal, "proposed")
        if retarget_from is not None:
            key = (offset, new, st.bias_for(valve_id))
            if cal.dry_logged == key and now_ts - cal.last_dry < CAL_MIN_INTERVAL:
                return
            cal.dry_logged = key
        elif now_ts - cal.last_dry < CAL_MIN_INTERVAL:
            return
        cal.last_dry = now_ts
        if retarget_from is None and med is not None:
            self.ctl._tlog(
                "[PRÓBAÜZEM] %s: a kalibrációt %+g -> %+g °C-ra állítanám (a szelep mérése %s)",
                self.ctl._valve_label(valve_id),
                offset,
                new,
                self._diff_text(med, st.bias_for(valve_id)),
            )
        else:
            self.ctl._tlog(
                "[PRÓBAÜZEM] %s: az eltolás %s -> %s °C, a kalibrációt %+g -> %+g °C-ra állítanám%s",
                self.ctl._valve_label(valve_id),
                trvlog.signed(_ui(retarget_from)),
                trvlog.signed(st.offset_for(valve_id)),
                offset,
                new,
                _GUESS_NOTE if cal.guessed else "",
            )
        self.ctl._emit(
            "valve_calibrated",
            st,
            valve=valve_id,
            from_offset=offset,
            to_offset=new,
            difference=None if med is None or retarget_from is not None else round(med, 2),
            target_difference=st.bias_for(valve_id),
            trv_offset=st.offset_for(valve_id),
            dry_run=True,
            reason="auto" if retarget_from is None else "retarget",
        )
        self._save_later()

    async def _async_write(
        self,
        valve_id: str,
        cal: ValveCal,
        number: str,
        offset: float,
        new: float,
        med: float,
        now_ts: float,
        bias: float = 0.0,
        *,
        retarget_from: float | None = None,
    ) -> None:
        """A kalibráció módosítása. `retarget_from` megadva az eltolás megváltoztatása miatti módosításról
        van szó (az előző eltolás értéke): annak nincs mérése, és hatását nem ítéljük meg."""
        ctl = self.ctl
        if cal.orig is None:
            cal.orig = offset
        # Előre írt rekord: a módosítás előtt a lemezre kerül, mit készülünk csinálni. Újraindítás után
        # a plugin a szám-entitás állapotából látja, megtörtént-e, és az időközök sem nullázódnak.
        cal.pending = {
            "from": offset,
            "to": new,
            "ts": now_ts,
            "diff": med,
            "sent": False,
            "done": False,
            "judge": retarget_from is None,
            "bias": bias,  # az eltolás, amihez a módosítás igazít (leállás után a rögzített igazítás pótlásához)
        }
        before = (cal.last_write, list(cal.writes), self._last_global)
        cal.last_write = now_ts
        cal.writes = [t for t in cal.writes if now_ts - t < 86400] + [now_ts]
        self._last_global = now_ts
        await ctl._async_save()
        ok = await ctl._entity_call(
            "number", number, "set_value", value=new, _warn=number not in ctl._cmd_fail
        )
        if not ctl._cmd_result(number, ok):
            cal.pending = None
            if retarget_from is not None:
                # A felhasználó kérte, és a parancs biztosan nem ment el: ne merítse a napi keretet, a
                # következő próbálkozást csak a parancs-hibák egyre ritkuló újrapróbálása korlátozza.
                cal.last_write, cal.writes, self._last_global = before
            self._stop(cal, "failed", "command")
            await ctl._async_save()
            return
        cal.pending["sent"] = True
        cal.last_adjusted = now_ts
        cal.last_from = offset
        cal.samples.clear()
        cal.settle_until = now_ts + CAL_SETTLE_SECONDS
        self._remember_target(cal, bias, new)  # a szelep mostantól erre az eltolásra van beállítva
        if retarget_from is None:
            cal.guessed = False  # mérésből számolt módosítás: a kiinduló érték már nem becsült
        else:
            cal.recheck_until = 0.0  # az új, még igazolatlan igazítást a következő csendes mérés ne várja ki az újramérés idejét
            cal.fine_done = False  # új eltolás: új igazítási kör (újra jár egy szűk tűrésű finomítás)
        self._set(cal, "verifying", "confirm")
        if retarget_from is None:
            self.ctl._tlog(
                "%s: kalibráció-módosítás elküldve: %+g -> %+g °C (a szelep mérése %s); a hatását a következő "
                "csendes mérés igazolja",
                self.ctl._valve_label(valve_id),
                offset,
                new,
                self._diff_text(med, bias),
            )
        elif cal.guessed:
            # nincs rögzített előző eltolás: a "régi" érték becslés, nem egy korábbi beállítás (nem "eltolás A -> B")
            self.ctl._tlog(
                "%s: a kívánt eltolás %s °C, a szelep igazítása becsült %s °C: a kalibráció módosítása elküldve: "
                "%+g -> %+g °C; a pontos beállítást a következő csendes mérés igazolja",
                self.ctl._valve_label(valve_id),
                trvlog.signed(_ui(bias)),
                trvlog.signed(_ui(retarget_from)),
                offset,
                new,
            )
        else:
            self.ctl._tlog(
                "%s: az eltolás %s -> %s °C, a kalibráció módosítása elküldve: %+g -> %+g °C; a pontos "
                "beállítást a következő csendes mérés igazolja",
                self.ctl._valve_label(valve_id),
                trvlog.signed(_ui(retarget_from)),
                trvlog.signed(_ui(bias)),
                offset,
                new,
            )
        self._save_later()

    def _add_strike(self, st: "RoomStatus", valve_id: str, cal: ValveCal, now_ts: float, why: str) -> bool:
        """Hatástalan módosítás nyilvántartása; igaz, ha emiatt a szelep felfüggesztődött."""
        cal.strikes += 1
        self._save_later()
        if cal.strikes < CAL_MAX_STRIKES:
            return False
        self._suspend(st, valve_id, cal, now_ts, why)
        return True

    def _suspend(self, st: "RoomStatus", valve_id: str, cal: ValveCal, now_ts: float, why: str) -> None:
        """2.19: fokozatos felfüggesztés (1, 3, majd 7 nap). Megjegyzi a kívánt eltolást: ha a felhasználó átállítja,
        a felfüggesztés feloldódik (lásd `_bias_changed_since_suspend`)."""
        seconds = CAL_SUSPEND_STEPS[min(max(cal.susp_level, 0), len(CAL_SUSPEND_STEPS) - 1)]
        cal.susp_level = min(max(cal.susp_level, 0) + 1, len(CAL_SUSPEND_STEPS))
        cal.suspended_until = now_ts + seconds
        cal.susp_bias = st.bias_for(valve_id)
        cal.susp_why = why
        days = max(round(seconds / 86400), 1)
        self._sync_issue(valve_id, st.name, True, seconds)
        _LOGGER.warning(
            "%s: a kalibráció %d napra felfüggesztve (ok: %s); feloldható a szelep TRV eltolásának átállításával vagy a "
            "meross_boiler_sync.reset_calibration szolgáltatással",
            valve_id,
            days,
            why,
        )
        self.ctl._emit("valve_calibration_suspended", st, valve=valve_id, days=days, reason=why)
        self._save_later()

    @staticmethod
    def _bias_changed_since_suspend(cal: ValveCal, st: "RoomStatus", valve_id: str) -> bool:
        """A felhasználó a felfüggesztés óta átállította-e a szelep TRV eltolását.

        A 2.19 előtt felfüggesztett szelepnél nincs rögzítve a felfüggesztéskori eltolás: ott az a viszonyítás, amihez a
        szelep igazítva van (ha a kívánt eltolás ettől eltér, a felhasználó kérése még nem teljesült); ha ez sem ismert,
        a mostani eltolást jegyezzük meg, és az ezutáni változás számít."""
        bias = st.bias_for(valve_id)
        if cal.susp_bias is not None:
            return abs(bias - cal.susp_bias) >= CAL_BIAS_MIN_SHIFT
        if cal.target is not None:
            return abs(bias - cal.target) >= CAL_BIAS_MIN_SHIFT
        cal.susp_bias = bias
        return False

    def reset(self, valve_ids: list[str]) -> list[str]:
        """2.19 (`reset_calibration` szolgáltatás): a megadott szelepek kalibrációs hibaállapotának törlése: hibapontok,
        felfüggesztés (és a fokozata), függő ellenőrzés és visszaállítás, késői visszaállások, várakozások. Az eredeti
        kalibráció, a szelep ismert igazítása és a módosítások napi kerete megmarad. Visszaadja az érintett szelepeket."""
        done: list[str] = []
        for valve_id in valve_ids:
            cal = self.cal.get(valve_id)
            if cal is None:
                continue
            cal.strikes = 0
            cal.suspended_until = 0.0
            cal.susp_level = 0
            cal.susp_bias = cal.susp_why = None
            cal.pending = None
            cal.revert = None
            cal.late_reverts = []
            cal.blind_hold_until = cal.recheck_until = cal.settle_until = cal.wait_until = 0.0
            cal.fine_done = False
            cal.samples.clear()
            self._set(cal, "waiting", None)
            self.ctl._cmd_fail.pop(self._ent.get(valve_id, {}).get("number") or "", None)
            done.append(valve_id)
        return done

    async def _async_ineffective(
        self,
        st: "RoomStatus",
        valve_id: str,
        cal: ValveCal,
        number: str,
        pend: dict[str, Any],
        med: float,
        now_ts: float,
    ) -> None:
        """A módosítás nem vitte közelebb a szelepet a szoba hőmérőjéhez: visszaállítja, és számolja."""
        _LOGGER.warning(
            "%s: a kalibráció módosítása (%+g -> %+g °C) nem hozta közelebb a szelep mérését a szoba "
            "hőmérőjéhez (előtte %.1f, utána %.1f °C eltérés); visszaállítom az előző értéket",
            valve_id,
            pend["from"],
            pend["to"],
            pend["diff"],
            med,
        )
        cal.pending = None
        cal.samples.clear()
        cal.settle_until = now_ts + CAL_SETTLE_SECONDS
        cal.blind_hold_until = now_ts + CAL_MIN_INTERVAL
        cal.forget_target()  # a visszaállítás után a szelep nem a rögzített értéken áll
        suspended = self._add_strike(st, valve_id, cal, now_ts, "ineffective")
        cal.revert = {"from": pend["to"], "to": pend["from"], "n": 0, "ts": 0.0}
        await self.ctl._async_save()  # a visszaállítási szándék a lemezen van, mielőtt a parancs elmegy
        await self._async_continue_revert(st, valve_id, cal, number, pend["to"], now_ts)
        if suspended:
            self._set(cal, "suspended")
        else:
            self._set(cal, "waiting", "reverted")

    async def _async_continue_revert(
        self, st: "RoomStatus", valve_id: str, cal: ValveCal, number: str, offset: float, now_ts: float
    ) -> bool:
        """A visszaállítás küldése / követése. Igaz, ha ebben a körben ez volt a teendő."""
        ctl = self.ctl
        rev = cal.revert
        if rev is None:
            return False
        if _near(offset, rev["to"]):
            # megvan: az előző érték visszakerült
            cal.revert = None
            cal.forget_target()
            self._announce(st, valve_id, rev["from"], rev["to"], cal.last_diff, "revert")
            self._save_later()
            return False
        if not _near(offset, rev["from"]):
            cal.revert = None  # a felhasználó közben máshova állította: nem írjuk felül
            self._save_later()
            return False
        if now_ts - rev["ts"] < CAL_CONFIRM_SECONDS:
            self._set(cal, "waiting", "reverting")
            return True
        if rev["n"] >= CAL_REVERT_TRIES:
            cal.revert = None
            _LOGGER.warning(
                "%s: a kalibrációt nem sikerült visszaállítani (%s: %+g °C). Állítsd vissza kézzel a(z) %s "
                "entitáson %+g °C-ra",
                valve_id,
                number,
                rev["from"],
                number,
                rev["to"],
            )
            if not cal.suspended_until:
                self._suspend(st, valve_id, cal, now_ts, "revert_failed")
            self._save_later()
            return False
        if ctl._cmd_blocked(number):
            self._set(cal, "waiting", "backoff")
            return True
        rev["n"] += 1
        rev["ts"] = now_ts
        cal.last_write = now_ts
        cal.writes = [t for t in cal.writes if now_ts - t < 86400] + [now_ts]
        self._last_global = now_ts
        ok = await ctl._entity_call(
            "number", number, "set_value", value=rev["to"], _warn=number not in ctl._cmd_fail
        )
        ctl._cmd_result(number, ok)
        self._save_later()
        self._set(cal, "waiting", "reverting")
        return True
