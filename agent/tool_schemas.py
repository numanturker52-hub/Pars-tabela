from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


def _coerce_int(v: Any, default: int) -> int:
    if v is None:
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class EmptyArgs(_StrictModel):
    pass


class PathArgs(_StrictModel):
    path: str


class ArchiveArgs(_StrictModel):
    path: str
    destination: str = ""


class RenameArgs(_StrictModel):
    path: str
    new_name: str


class OpenWithArgs(_StrictModel):
    path: str
    app: str


class DestArgs(_StrictModel):
    destination: str = ""


class OptionalPathArgs(_StrictModel):
    path: str = ""


class VolumeArgs(_StrictModel):
    action: Literal["mute", "unmute", "up", "down", "toggle", "get"] = "mute"
    steps: int = Field(default=5, ge=1, le=50)

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "mute").strip().lower()
        if s in {"kapat", "kes", "sustur", "off", "sessiz"}:
            return "mute"
        if s in {"ac", "aç", "on"}:
            return "unmute"
        if s in {"durum", "status", "read"}:
            return "get"
        return s

    @field_validator("steps", mode="before")
    @classmethod
    def _steps(cls, v: Any) -> int:
        return _coerce_int(v, 5)


class MediaArgs(_StrictModel):
    action: Literal["next", "prev", "stop", "play"] = "play"

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "play").strip().lower()
        if s in {"pause", "toggle"}:
            return "play"
        return s


class BrightnessArgs(_StrictModel):
    action: Literal["up", "down", "set", "get"] = "get"
    percent: int = Field(default=50, ge=0, le=100)

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read"}:
            return "get"
        return s

    @field_validator("percent", mode="before")
    @classmethod
    def _percent(cls, v: Any) -> int:
        return max(0, min(_coerce_int(v, 50), 100))


class ThemeArgs(_StrictModel):
    action: Literal["dark", "light", "toggle", "get"] = "get"

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read"}:
            return "get"
        if s in {"karanlik", "night"}:
            return "dark"
        if s == "aydinlik":
            return "light"
        return s


class WifiControlArgs(_StrictModel):
    action: Literal["disconnect", "connect", "on", "off"] = "disconnect"
    profile: str = ""

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "disconnect").strip().lower()
        if s in {"kes", "disconnect"}:
            return "disconnect"
        if s in {"kapat", "off", "disable"}:
            return "off"
        if s in {"baglan", "connect"}:
            return "connect"
        if s in {"ac", "aç", "on", "enable"}:
            return "on"
        return s


class RadioToggleArgs(_StrictModel):
    action: Literal["on", "off", "toggle", "get"] = "get"

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "enable", "baglan", "connect", "dnd"}:
            return "on"
        if s in {"kapat", "disable", "kes", "disconnect"}:
            return "off"
        return s


class PrivacyArgs(_StrictModel):
    target: Literal["camera", "microphone", "location"] = "camera"
    action: Literal["on", "off", "toggle", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "camera").strip().lower()
        if s in {"kamera", "webcam", "cam"}:
            return "camera"
        if s in {"mikrofon", "mic"}:
            return "microphone"
        if s in {"konum", "gps"}:
            return "location"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "enable", "allow", "izin"}:
            return "on"
        if s in {"kapat", "disable", "deny", "kes"}:
            return "off"
        return s


class ExplorerArgs(_StrictModel):
    target: Literal[
        "hidden",
        "extensions",
        "desktop",
        "clipboard",
        "compact",
        "preview",
        "checkbox",
        "launch",
        "superhidden",
        "menus",
        "row",
        "tips",
        "confirm",
        "separate",
        "compcolor",
        "recent",
        "frequent",
        "navexpand",
        "allfolders",
        "emptydrives",
        "iconshadow",
        "sharewizard",
        "alphasel",
        "thumbs",
        "overlay",
        "persist",
    ] = "hidden"
    action: Literal["on", "off", "toggle", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "hidden").strip().lower()
        if s in {"gizli", "hiddenfiles", "gizli-dosya"}:
            return "hidden"
        if s in {"uzanti", "extension", "extensions", "fileext"}:
            return "extensions"
        if s in {"simge", "icons", "desktop-icons"}:
            return "desktop"
        if s in {"pano", "win+v", "clipboard-history"}:
            return "clipboard"
        if s in {"kompakt", "compact", "compactmode"}:
            return "compact"
        if s in {"onizleme", "önizleme", "preview", "previewpane"}:
            return "preview"
        if s in {"checkbox", "onay", "isaret", "kutucuk"}:
            return "checkbox"
        if s in {"launch", "bupc", "thispc", "hizlierisim"}:
            return "launch"
        if s in {"superhidden", "sistem", "korumali", "protected"}:
            return "superhidden"
        if s in {"menus", "gezginmenu", "alwaysmenus"}:
            return "menus"
        if s in {"row", "satir", "fullrow"}:
            return "row"
        if s in {"tips", "ipucu", "infotip"}:
            return "tips"
        if s in {"confirm", "silmeonay", "deleteconfirm"}:
            return "confirm"
        if s in {"separate", "ayrisurec", "separateprocess"}:
            return "separate"
        if s in {"compcolor", "sikistirilmis", "compressed"}:
            return "compcolor"
        if s in {"recent", "sondosya", "showrecent"}:
            return "recent"
        if s in {"frequent", "sikkullan", "showfrequent"}:
            return "frequent"
        if s in {"navexpand", "agac", "expandfolder"}:
            return "navexpand"
        if s in {"allfolders", "tumklasor", "showallfolders"}:
            return "allfolders"
        if s in {"emptydrives", "bossurucu"}:
            return "emptydrives"
        if s in {"iconshadow", "simgegolge"}:
            return "iconshadow"
        if s in {"sharewizard", "paylasimsihir"}:
            return "sharewizard"
        if s in {"alphasel", "yarisaydam"}:
            return "alphasel"
        if s in {"thumbs", "kucukresim", "thumbnails"}:
            return "thumbs"
        if s in {"overlay", "kisayoloku"}:
            return "overlay"
        if s in {"persist", "gezginacilista"}:
            return "persist"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "enable", "goster", "göster", "show"}:
            return "on"
        if s in {"kapat", "disable", "gizle", "hide"}:
            return "off"
        return s


class AccessArgs(_StrictModel):
    target: Literal[
        "narrator",
        "contrast",
        "sticky",
        "magnifier",
        "colorfilter",
        "filter",
        "togglekeys",
        "mousekeys",
        "numlock",
        "showsounds",
        "autocorrect",
        "predict",
        "dblspace",
    ] = "narrator"
    action: Literal["on", "off", "toggle", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "narrator").strip().lower()
        if s in {"anlatici", "anlatıcı"}:
            return "narrator"
        if s in {"kontrast", "highcontrast", "yuksek-kontrast"}:
            return "contrast"
        if s in {"yapiskan", "stickykeys", "tuslar"}:
            return "sticky"
        if s in {"buyutec", "magnify"}:
            return "magnifier"
        if s in {"renk", "invert", "colorfilter", "renk-filtresi"}:
            return "colorfilter"
        if s in {"filtre", "suzme", "filterkeys", "filter"}:
            return "filter"
        if s in {"degistir", "togglekeys", "toggle-keys", "degistirme"}:
            return "togglekeys"
        if s in {"mousekeys", "faretus", "fare-tuslari", "numpad"}:
            return "mousekeys"
        if s in {"numlock", "num-lock"}:
            return "numlock"
        if s in {"showsounds", "gorselses"}:
            return "showsounds"
        if s in {"autocorrect", "otoduzelt"}:
            return "autocorrect"
        if s in {"predict", "yazioneri"}:
            return "predict"
        if s in {"dblspace", "ciftbosluk"}:
            return "dblspace"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "enable", "goster", "göster"}:
            return "on"
        if s in {"kapat", "disable", "durdur", "gizle"}:
            return "off"
        return s


class TaskbarArgs(_StrictModel):
    target: Literal[
        "autohide",
        "widgets",
        "search",
        "taskview",
        "combine",
        "align",
        "endtask",
        "copilot",
        "touchkb",
        "pen",
        "chat",
        "tbanim",
    ] = "autohide"
    action: Literal["on", "off", "toggle", "get", "left", "center"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "autohide").strip().lower()
        if s in {"gizle", "hide", "otomatik"}:
            return "autohide"
        if s in {"widget", "ogeler"}:
            return "widgets"
        if s in {"arama", "searchbox"}:
            return "search"
        if s in {"taskview", "gorev-gorunumu", "task-view"}:
            return "taskview"
        if s in {"combine", "birlestir", "glom"}:
            return "combine"
        if s in {"align", "hizala", "ortalama"}:
            return "align"
        if s in {"endtask", "sonlandir", "end-task"}:
            return "endtask"
        if s in {"copilot", "copilotbtn", "copilot-button"}:
            return "copilot"
        if s in {"touchkb", "touchkeyboard", "dokunmatik-klavye"}:
            return "touchkb"
        if s in {"pen", "kalem", "ink"}:
            return "pen"
        if s in {"chat", "sohbet", "chatbtn"}:
            return "chat"
        if s in {"tbanim", "taskbaranim"}:
            return "tbanim"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "enable", "goster", "göster"}:
            return "on"
        if s in {"kapat", "disable", "gizle", "hide"}:
            return "off"
        if s in {"sola", "sol", "left"}:
            return "left"
        if s in {"orta", "ortala", "center"}:
            return "center"
        return s


class DisplayArgs(_StrictModel):
    mode: Literal["internal", "clone", "extend", "external"] = "extend"

    @field_validator("mode", mode="before")
    @classmethod
    def _mode(cls, v: Any) -> str:
        s = str(v or "extend").strip().lower()
        if s in {"pc", "yalniz", "yalnız", "internal", "sadece-bu"}:
            return "internal"
        if s in {"kopyala", "duplicate", "clone"}:
            return "clone"
        if s in {"genislet", "genişlet", "extend"}:
            return "extend"
        if s in {"ikinci", "external", "projektor", "projektör"}:
            return "external"
        return s


class PlaybackArgs(_StrictModel):
    target: Literal["speaker", "headphone", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"hoparlor", "hoparlör", "speaker", "speakers"}:
            return "speaker"
        if s in {"kulaklik", "kulaklık", "headphone", "headset"}:
            return "headphone"
        if s in {"durum", "status"}:
            return "get"
        return s


class PowerPlanArgs(_StrictModel):
    plan: Literal["balanced", "saver", "high", "get"] = "get"

    @field_validator("plan", mode="before")
    @classmethod
    def _plan(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"dengeli", "balanced", "balance"}:
            return "balanced"
        if s in {"tasarruf", "saver", "min"}:
            return "saver"
        if s in {"yuksek", "high", "max", "performans"}:
            return "high"
        if s in {"durum", "status", "read"}:
            return "get"
        return s


class AppearanceArgs(_StrictModel):
    target: Literal[
        "transparency",
        "animation",
        "scrollbar",
        "shake",
        "peek",
        "accent",
        "drag",
        "screensaver",
        "cues",
        "beep",
        "cleartype",
        "shadow",
        "hottrack",
        "menuanim",
        "comboanim",
        "tooltipanim",
        "selfade",
        "smoothscroll",
        "tooltipfade",
        "menufade",
        "flatmenu",
        "sssecure",
        "clientanim",
    ] = "transparency"
    action: Literal["on", "off", "toggle", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "transparency").strip().lower()
        if s in {"seffaflik", "şeffaflık", "transparency", "seffaf"}:
            return "transparency"
        if s in {"animasyon", "animation", "animasyonlar"}:
            return "animation"
        if s in {"kaydirma", "scrollbar", "scrollbars"}:
            return "scrollbar"
        if s in {"sallama", "shake", "aero"}:
            return "shake"
        if s in {"peek", "aeropeek"}:
            return "peek"
        if s in {"baslik", "title", "accent"}:
            return "accent"
        if s in {"surukle", "drag", "icerik"}:
            return "drag"
        if s in {"koruyucu", "screensaver", "saver"}:
            return "screensaver"
        if s in {"cues", "altcizgi", "ipuclari"}:
            return "cues"
        if s in {"beep", "bip"}:
            return "beep"
        if s in {"cleartype", "yumusatma", "font"}:
            return "cleartype"
        if s in {"shadow", "golge"}:
            return "shadow"
        if s in {"hottrack", "vurgu"}:
            return "hottrack"
        if s in {"menuanim", "menuanimation"}:
            return "menuanim"
        if s in {"comboanim", "comboanimation", "aciliranim"}:
            return "comboanim"
        if s in {"tooltipanim", "ipucuanim"}:
            return "tooltipanim"
        if s in {"selfade", "secimsol"}:
            return "selfade"
        if s in {"smoothscroll", "yumusakkaydir"}:
            return "smoothscroll"
        if s in {"tooltipfade", "ipucusol"}:
            return "tooltipfade"
        if s in {"menufade", "menusol"}:
            return "menufade"
        if s in {"flatmenu", "duzmenu"}:
            return "flatmenu"
        if s in {"sssecure", "saverlock", "koruyucukilit"}:
            return "sssecure"
        if s in {"clientanim", "pencereici"}:
            return "clientanim"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "aç", "enable"}:
            return "on"
        if s in {"kapat", "disable"}:
            return "off"
        return s


class PointerFxArgs(_StrictModel):
    target: Literal[
        "vanish",
        "trails",
        "inactive",
        "clicklock",
        "swap",
        "reverse",
        "sonar",
        "hover",
        "cursorshadow",
    ] = "vanish"
    action: Literal["on", "off", "toggle", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "vanish").strip().lower()
        if s in {"imlec", "vanish", "yazarken"}:
            return "vanish"
        if s in {"izi", "trails", "iz"}:
            return "trails"
        if s in {"inactive", "wheel", "arka"}:
            return "inactive"
        if s in {"clicklock", "tiklama"}:
            return "clicklock"
        if s in {"swap", "solak", "buttons"}:
            return "swap"
        if s in {"reverse", "ters", "dogal"}:
            return "reverse"
        if s in {"sonar", "imlecbul"}:
            return "sonar"
        if s in {"hover", "odak", "xmouse"}:
            return "hover"
        if s in {"cursorshadow", "imlecgolge"}:
            return "cursorshadow"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"ac", "aç", "enable"}:
            return "on"
        if s in {"kapat", "disable"}:
            return "off"
        return s


class IdleArgs(_StrictModel):
    target: Literal["display", "sleep"] = "display"
    action: Literal["never", "default", "get"] = "get"

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, v: Any) -> str:
        s = str(v or "display").strip().lower()
        if s in {"ekran", "monitor", "monitör", "video", "display"}:
            return "display"
        if s in {"uyku", "sleep", "bekleme"}:
            return "sleep"
        return s

    @field_validator("action", mode="before")
    @classmethod
    def _action(cls, v: Any) -> str:
        s = str(v or "get").strip().lower()
        if s in {"status", "read", "durum"}:
            return "get"
        if s in {"never", "on", "ac", "aç", "none", "0"}:
            return "never"
        if s in {"default", "off", "kapat", "timed"}:
            return "default"
        return s


class DeletePathArgs(_StrictModel):
    path: str
    permanent: bool = False


class ListDirArgs(_StrictModel):
    path: str = "."
    pattern: str = "*"
    recursive: bool = False


class ReadFileArgs(_StrictModel):
    path: str
    max_chars: int = Field(default=12000, ge=100, le=100_000)

    @field_validator("max_chars", mode="before")
    @classmethod
    def _max_chars(cls, v: Any) -> int:
        return _coerce_int(v, 12000)


class WriteFileArgs(_StrictModel):
    path: str
    content: str
    append: bool = False


class CopyMoveArgs(_StrictModel):
    source: str
    destination: str


class SearchFilesArgs(_StrictModel):
    root: str
    query: str
    max_results: int = Field(default=100, ge=1, le=500)

    @field_validator("max_results", mode="before")
    @classmethod
    def _max_results(cls, v: Any) -> int:
        return _coerce_int(v, 100)


class ShellArgs(_StrictModel):
    command: str
    timeout: int = Field(default=120, ge=5, le=600)

    @field_validator("timeout", mode="before")
    @classmethod
    def _timeout(cls, v: Any) -> int:
        return _coerce_int(v, 120)


class OpenAppArgs(_StrictModel):
    target: str


class GetProcessesArgs(_StrictModel):
    top: int = Field(default=15, ge=1, le=100)

    @field_validator("top", mode="before")
    @classmethod
    def _top(cls, v: Any) -> int:
        return _coerce_int(v, 15)


class KillProcessArgs(_StrictModel):
    pid: int

    @field_validator("pid", mode="before")
    @classmethod
    def _pid(cls, v: Any) -> int:
        return int(v)


class ClipboardWriteArgs(_StrictModel):
    text: str


class ClipboardHistoryArgs(_StrictModel):
    limit: int = Field(default=20, ge=1, le=50)

    @field_validator("limit", mode="before")
    @classmethod
    def _limit(cls, v: Any) -> int:
        return _coerce_int(v, 20)


class ClipboardRestoreArgs(_StrictModel):
    index: int = Field(ge=1, le=50)

    @field_validator("index", mode="before")
    @classmethod
    def _index(cls, v: Any) -> int:
        return _coerce_int(v, 1)


class WebSearchArgs(_StrictModel):
    query: str = Field(min_length=1)
    max_results: int = Field(default=5, ge=1, le=10)

    @field_validator("max_results", mode="before")
    @classmethod
    def _max_results(cls, v: Any) -> int:
        return _coerce_int(v, 5)


class WebFetchArgs(_StrictModel):
    url: str = Field(min_length=1)
    max_chars: int = Field(default=8000, ge=500, le=50_000)

    @field_validator("max_chars", mode="before")
    @classmethod
    def _max_chars(cls, v: Any) -> int:
        return _coerce_int(v, 8000)


class WebResearchArgs(_StrictModel):
    query: str = Field(min_length=1)
    max_results: int = Field(default=4, ge=1, le=10)
    fetch_top: int = Field(default=2, ge=0, le=5)

    @field_validator("max_results", mode="before")
    @classmethod
    def _max_results(cls, v: Any) -> int:
        return _coerce_int(v, 4)

    @field_validator("fetch_top", mode="before")
    @classmethod
    def _fetch_top(cls, v: Any) -> int:
        return _coerce_int(v, 2)


class RememberArgs(_StrictModel):
    key: str
    value: str


class ScheduleTaskArgs(_StrictModel):
    instruction: str
    schedule_type: Literal["once", "daily", "weekly", "interval"]
    schedule_value: str
    name: str = ""


class TaskIdArgs(_StrictModel):
    task_id: int

    @field_validator("task_id", mode="before")
    @classmethod
    def _task_id(cls, v: Any) -> int:
        return int(v)


# --- Ekran gorme (vision) ---


class ScreenCaptureArgs(_StrictModel):
    region: str = ""
    save_path: str = ""


class ScreenReadTextArgs(_StrictModel):
    region: str = ""
    lang: str = "tur+eng"


class ScreenDescribeArgs(_StrictModel):
    prompt: str = ""
    region: str = ""


class FindOnScreenArgs(_StrictModel):
    text: str = Field(min_length=1)
    region: str = ""
    lang: str = "tur+eng"


class ClickTextArgs(_StrictModel):
    text: str = Field(min_length=1)
    button: Literal["left", "right", "middle"] = "left"
    clicks: int = Field(default=1, ge=1, le=3)
    region: str = ""
    lang: str = "tur+eng"

    @field_validator("clicks", mode="before")
    @classmethod
    def _clicks(cls, v: Any) -> int:
        return _coerce_int(v, 1)


# --- GUI otomasyonu ---


class MouseMoveArgs(_StrictModel):
    x: int
    y: int
    duration: float = 0.2

    @field_validator("x", "y", mode="before")
    @classmethod
    def _xy(cls, v: Any) -> int:
        return _coerce_int(v, 0)


class MouseClickArgs(_StrictModel):
    x: int | None = None
    y: int | None = None
    button: Literal["left", "right", "middle"] = "left"
    clicks: int = Field(default=1, ge=1, le=3)

    @field_validator("clicks", mode="before")
    @classmethod
    def _clicks(cls, v: Any) -> int:
        return _coerce_int(v, 1)


class MouseScrollArgs(_StrictModel):
    amount: int

    @field_validator("amount", mode="before")
    @classmethod
    def _amount(cls, v: Any) -> int:
        return _coerce_int(v, 0)


class TypeTextArgs(_StrictModel):
    text: str
    interval: float = 0.02


class StartMenuSearchArgs(_StrictModel):
    query: str = Field(min_length=1)


class PressKeysArgs(_StrictModel):
    keys: str = Field(min_length=1)


class WindowTitleArgs(_StrictModel):
    title: str = Field(min_length=1)


class MoveWindowArgs(_StrictModel):
    title: str = Field(min_length=1)
    x: int
    y: int

    @field_validator("x", "y", mode="before")
    @classmethod
    def _xy(cls, v: Any) -> int:
        return _coerce_int(v, 0)


class ResizeWindowArgs(_StrictModel):
    title: str = Field(min_length=1)
    width: int = Field(ge=1)
    height: int = Field(ge=1)

    @field_validator("width", "height", mode="before")
    @classmethod
    def _wh(cls, v: Any) -> int:
        return _coerce_int(v, 1)


class WindowActionArgs(_StrictModel):
    title: str = Field(min_length=1)
    action: Literal["minimize", "maximize", "restore", "close"]


# --- Proaktif tetikleyiciler (watch) ---


class WatchFolderArgs(_StrictModel):
    path: str = Field(min_length=1)
    instruction: str = Field(min_length=1)
    events: str = "created,modified"
    patterns: str = "*"
    recursive: bool = False
    debounce_secs: int = Field(default=5, ge=0, le=3600)
    name: str = ""

    @field_validator("debounce_secs", mode="before")
    @classmethod
    def _debounce(cls, v: Any) -> int:
        return _coerce_int(v, 5)


class WatchClipboardArgs(_StrictModel):
    instruction: str = Field(min_length=1)
    patterns: str = "*"
    debounce_secs: int = Field(default=5, ge=0, le=3600)
    name: str = ""

    @field_validator("debounce_secs", mode="before")
    @classmethod
    def _debounce(cls, v: Any) -> int:
        return _coerce_int(v, 5)


class WatchIdArgs(_StrictModel):
    watch_id: int

    @field_validator("watch_id", mode="before")
    @classmethod
    def _watch_id(cls, v: Any) -> int:
        return int(v)


# --- Yerel dosya zekasi (belge indeksi) ---


class IndexDocumentsArgs(_StrictModel):
    path: str = Field(min_length=1)
    patterns: str = "*"
    recursive: bool = True


class SearchDocumentsArgs(_StrictModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("top_k", mode="before")
    @classmethod
    def _top_k(cls, v: Any) -> int:
        return _coerce_int(v, 5)


class ClearIndexArgs(_StrictModel):
    path: str = ""


class NotifyArgs(_StrictModel):
    message: str = Field(min_length=1)
    title: str = "PC Agent"


class RemindArgs(_StrictModel):
    message: str = Field(min_length=1)
    minutes: int = Field(default=0, ge=0, le=10080)
    hours: int = Field(default=0, ge=0, le=168)
    at: str = ""

    @field_validator("minutes", mode="before")
    @classmethod
    def _minutes(cls, v: Any) -> int:
        return _coerce_int(v, 0)

    @field_validator("hours", mode="before")
    @classmethod
    def _hours(cls, v: Any) -> int:
        return _coerce_int(v, 0)


class EnableStartupArgs(_StrictModel):
    mode: Literal["ui", "daemon"] = "ui"

    @field_validator("mode", mode="before")
    @classmethod
    def _mode(cls, v: Any) -> str:
        s = str(v or "ui").strip().lower()
        return s if s in ("ui", "daemon") else "ui"


TOOL_ARG_MODELS: dict[str, type[BaseModel]] = {
    "list_dir": ListDirArgs,
    "read_file": ReadFileArgs,
    "write_file": WriteFileArgs,
    "copy_path": CopyMoveArgs,
    "move_path": CopyMoveArgs,
    "delete_path": DeletePathArgs,
    "create_dir": PathArgs,
    "search_files": SearchFilesArgs,
    "run_powershell": ShellArgs,
    "run_cmd": ShellArgs,
    "open_app": OpenAppArgs,
    "system_info": EmptyArgs,
    "get_processes": GetProcessesArgs,
    "kill_process": KillProcessArgs,
    "clipboard_read": EmptyArgs,
    "read_selection": EmptyArgs,
    "clipboard_write": ClipboardWriteArgs,
    "clipboard_history": ClipboardHistoryArgs,
    "clipboard_restore": ClipboardRestoreArgs,
    "clipboard_clear_history": EmptyArgs,
    "remember": RememberArgs,
    "schedule_task": ScheduleTaskArgs,
    "list_scheduled_tasks": EmptyArgs,
    "cancel_scheduled_task": TaskIdArgs,
    "enable_scheduled_task": TaskIdArgs,
    "disable_scheduled_task": TaskIdArgs,
    "web_search": WebSearchArgs,
    "web_fetch": WebFetchArgs,
    "web_research": WebResearchArgs,
    "screen_capture": ScreenCaptureArgs,
    "screen_read_text": ScreenReadTextArgs,
    "screen_describe": ScreenDescribeArgs,
    "find_on_screen": FindOnScreenArgs,
    "click_text": ClickTextArgs,
    "get_screen_size": EmptyArgs,
    "get_mouse_position": EmptyArgs,
    "mouse_move": MouseMoveArgs,
    "mouse_click": MouseClickArgs,
    "mouse_scroll": MouseScrollArgs,
    "type_text": TypeTextArgs,
    "press_keys": PressKeysArgs,
    "start_menu_search": StartMenuSearchArgs,
    "list_windows": EmptyArgs,
    "activate_window": WindowTitleArgs,
    "move_window": MoveWindowArgs,
    "resize_window": ResizeWindowArgs,
    "window_action": WindowActionArgs,
    "watch_folder": WatchFolderArgs,
    "watch_clipboard": WatchClipboardArgs,
    "list_watches": EmptyArgs,
    "cancel_watch": WatchIdArgs,
    "enable_watch": WatchIdArgs,
    "disable_watch": WatchIdArgs,
    "index_documents": IndexDocumentsArgs,
    "search_documents": SearchDocumentsArgs,
    "clear_index": ClearIndexArgs,
    "index_status": EmptyArgs,
    "notify": NotifyArgs,
    "remind": RemindArgs,
    "enable_startup": EnableStartupArgs,
    "disable_startup": EmptyArgs,
    "startup_status": EmptyArgs,
    "lock_workstation": EmptyArgs,
    "empty_recycle_bin": EmptyArgs,
    "minimize_all_windows": EmptyArgs,
    "zip_path": ArchiveArgs,
    "unzip_path": ArchiveArgs,
    "battery_status": EmptyArgs,
    "volume_control": VolumeArgs,
    "media_control": MediaArgs,
    "brightness_control": BrightnessArgs,
    "theme_control": ThemeArgs,
    "wifi_status": EmptyArgs,
    "wifi_control": WifiControlArgs,
    "bluetooth_control": RadioToggleArgs,
    "nightlight_control": RadioToggleArgs,
    "focus_control": RadioToggleArgs,
    "privacy_control": PrivacyArgs,
    "battery_saver_control": RadioToggleArgs,
    "nearby_share_control": RadioToggleArgs,
    "airplane_control": RadioToggleArgs,
    "explorer_control": ExplorerArgs,
    "accessibility_control": AccessArgs,
    "taskbar_control": TaskbarArgs,
    "display_control": DisplayArgs,
    "playback_control": PlaybackArgs,
    "touchpad_control": RadioToggleArgs,
    "hotspot_control": RadioToggleArgs,
    "powerplan_control": PowerPlanArgs,
    "appearance_control": AppearanceArgs,
    "notification_control": RadioToggleArgs,
    "idle_control": IdleArgs,
    "gamemode_control": RadioToggleArgs,
    "snippingkey_control": RadioToggleArgs,
    "storage_sense_control": RadioToggleArgs,
    "rotation_control": RadioToggleArgs,
    "metered_control": RadioToggleArgs,
    "snap_control": RadioToggleArgs,
    "clockseconds_control": RadioToggleArgs,
    "touchscreen_control": RadioToggleArgs,
    "capture_control": RadioToggleArgs,
    "mouseacc_control": RadioToggleArgs,
    "pointerfx_control": PointerFxArgs,
    "autoplay_control": RadioToggleArgs,
    "mono_control": RadioToggleArgs,
    "rename_path": RenameArgs,
    "duplicate_path": PathArgs,
    "reveal_in_explorer": PathArgs,
    "copy_path_clipboard": PathArgs,
    "sleep_workstation": EmptyArgs,
    "hibernate_workstation": EmptyArgs,
    "monitor_off": EmptyArgs,
    "shutdown_workstation": EmptyArgs,
    "restart_workstation": EmptyArgs,
    "abort_shutdown": EmptyArgs,
    "open_with": OpenWithArgs,
    "print_path": PathArgs,
    "file_info": PathArgs,
    "save_clipboard_image": DestArgs,
    "create_shortcut": ArchiveArgs,
    "empty_temp": EmptyArgs,
    "disk_usage": OptionalPathArgs,
    "copy_text_clipboard": PathArgs,
}

TOOL_DESCRIPTIONS: dict[str, str] = {
    "list_dir": "Klasor icerigini listele",
    "read_file": "Metin dosyasi oku",
    "write_file": "Dosyaya yazi yaz",
    "copy_path": "Dosya veya klasor kopyala",
    "move_path": "Dosya veya klasor tasi",
    "delete_path": "Dosya veya klasor sil",
    "create_dir": "Klasor olustur",
    "search_files": "Dosya adinda arama yap",
    "run_powershell": "PowerShell komutu calistir",
    "run_cmd": "Windows cmd komutu calistir",
    "open_app": "Program veya dosya ac",
    "system_info": "Windows sistem bilgisi",
    "get_processes": "En cok CPU kullanan surecleri listele",
    "kill_process": "Sureci PID ile sonlandir",
    "clipboard_read": "Panodaki metni oku",
    "read_selection": "Aktif penceredeki secimi kopyalayip oku",
    "clipboard_write": "Panoya metin yaz",
    "clipboard_history": "Son kopyalanan metinleri listele",
    "clipboard_restore": "Pano gecmisinden kaydi panoya geri al (1=en yeni)",
    "clipboard_clear_history": "Pano gecmisini sil",
    "remember": "Kullanici tercihini kalici hafizaya kaydet",
    "schedule_task": "Talimati belirli saatte/tekrarla SQL gorev tablosuna kaydet",
    "list_scheduled_tasks": "Zamanlanmis gorevleri listele",
    "cancel_scheduled_task": "Zamanlanmis gorevi sil",
    "enable_scheduled_task": "Gorevi aktif et",
    "disable_scheduled_task": "Gorevi durdur",
    "web_search": "Internet aramasi yap (DuckDuckGo)",
    "web_fetch": "Web sayfasinin metin icerigini oku",
    "web_research": "Internet arastirmasi: ara + ilk sayfalari oku",
    "screen_capture": "Ekranin (veya bir bolgenin) goruntusunu PNG olarak al",
    "screen_read_text": "Ekrandaki metni OCR ile oku",
    "screen_describe": "Ekran goruntusunu gorsel modele gonderip ne oldugunu anlat",
    "find_on_screen": "Ekranda yaziyi OCR ile bul (konum dondurur, tiklamaz)",
    "click_text": "Ekrandaki yaziya OCR ile tikla",
    "get_screen_size": "Ekran cozunurlugunu ver",
    "get_mouse_position": "Fare imlecinin konumunu ver",
    "mouse_move": "Fareyi belirtilen x,y konumuna tasi",
    "mouse_click": "Fare ile tikla (konum opsiyonel)",
    "mouse_scroll": "Fare tekerini kaydir (+ yukari, - asagi)",
    "type_text": "Klavyeden metin yaz",
    "press_keys": "Tus(lar)a bas: 'enter', 'ctrl+c', 'a,b,c'",
    "start_menu_search": "Baslat aramasinda program/dosya ac (Win+S)",
    "list_windows": "Acik pencereleri listele",
    "activate_window": "Basligi eslesen pencereyi one getir",
    "move_window": "Pencereyi x,y konumuna tasi",
    "resize_window": "Pencereyi genislik,yukseklik olarak boyutlandir",
    "window_action": "Pencereyi kucult/buyut/eski hal/kapat",
    "watch_folder": "Klasoru izle: dosya olayinda talimat calistir ({path} kullanilabilir)",
    "watch_clipboard": "Panoyu izle: kopyalanan metinde talimat calistir ({text} kullanilabilir)",
    "list_watches": "Tanimli klasor izleyicilerini listele",
    "cancel_watch": "Klasor izleyiciyi sil",
    "enable_watch": "Klasor izleyiciyi aktif et",
    "disable_watch": "Klasor izleyiciyi durdur",
    "index_documents": "Klasordeki/dosyadaki belgeleri anlamsal arama icin indeksle",
    "search_documents": "Indekslenmis belgelerde anlamsal (anlam bazli) arama yap",
    "clear_index": "Belge indeksini temizle (yol verilirse sadece o yolu)",
    "index_status": "Belge indeksi durumu (dosya/parca sayisi)",
    "notify": "Windows masaustu bildirimi goster",
    "remind": "Belirli sure sonra hatirlat (minutes/hours veya at=HH:MM)",
    "enable_startup": "Windows oturum acilisinda ajanı baslat (ui veya daemon)",
    "disable_startup": "Oturum acilisindan kaldir",
    "startup_status": "Oturum acilisinda baslatma durumunu goster",
    "lock_workstation": "Windows oturumunu kilitle (Win+L)",
    "empty_recycle_bin": "Geri donusum kutusunu bosalt",
    "minimize_all_windows": "Tum acik pencereleri kucult",
    "zip_path": "Dosya veya klasoru zip arsivi yap",
    "unzip_path": "Zip arsivini ac",
    "battery_status": "Dizustu pil yuzdesi",
    "volume_control": "Ses: mute / unmute / up / down / get (Core Audio)",
    "media_control": "Medya: next / prev / stop / play (Windows tuslari)",
    "brightness_control": "Ekran parlakligi: up / down / set / get",
    "theme_control": "Windows temasi: dark / light / toggle / get",
    "wifi_status": "Wi-Fi baglanti durumu",
    "wifi_control": "Wi-Fi: disconnect / connect / on / off (radyo)",
    "bluetooth_control": "Bluetooth: on / off / toggle / get",
    "nightlight_control": "Gece isigi: on / off / toggle / get",
    "focus_control": "Rahatsiz etme (toast kapat): on / off / toggle / get",
    "privacy_control": "Kamera/mikrofon/konum izni: target + on / off / toggle / get",
    "battery_saver_control": "Pil tasarrufu: on / off / toggle / get",
    "nearby_share_control": "Yakindan paylas: on / off / toggle / get",
    "airplane_control": "Ucak modu: on / off / toggle / get (yonetici gerekebilir)",
    "explorer_control": (
        "Gezgin: hidden/extensions/desktop/clipboard/compact/preview/"
        "checkbox/launch/frequent/navexpand/allfolders/emptydrives/"
        "iconshadow/sharewizard/alphasel/thumbs/overlay/persist"
    ),
    "accessibility_control": (
        "Erisilebilirlik: narrator/contrast/sticky/filter/togglekeys/"
        "mousekeys/magnifier/colorfilter/numlock/showsounds/"
        "autocorrect/predict/dblspace"
    ),
    "taskbar_control": (
        "Gorev cubugu: autohide/widgets/search/taskview/combine/align/"
        "endtask/copilot/touchkb/pen/chat/tbanim"
    ),
    "display_control": "Ekran: internal / clone / extend / external (DisplaySwitch)",
    "playback_control": "Varsayilan oynatma: speaker / headphone / get",
    "touchpad_control": "Dokunmatik pad: on / off / toggle / get",
    "hotspot_control": "Mobil hotspot: on / off / toggle / get (yonetici)",
    "powerplan_control": "Guc plani: balanced / saver / high / get",
    "appearance_control": (
        "Seffaflik / animasyon / kaydirma / sallama / peek / baslik / "
        "surukle / koruyucu / alt cizgi / bip / cleartype / golge / vurgu / "
        "menu anim / combo / tooltip / secim sol / yumusak kaydir / "
        "ipucu sol / menu sol / duz menu / koruyucu kilit / pencere ici"
    ),
    "notification_control": "Windows bildirim toast: on / off / toggle / get",
    "idle_control": "Ekran/uyku zaman asimi: never / default / get",
    "gamemode_control": "Oyun modu: on / off / toggle / get",
    "snippingkey_control": "Print Screen kesme araci: on / off / toggle / get",
    "storage_sense_control": "Depolama algisi: on / off / toggle / get",
    "rotation_control": "Dondurme kilidi: on / off / toggle / get",
    "metered_control": "Wi-Fi kota (olculu baglanti): on / off / toggle / get",
    "snap_control": "Pencere yapistirma: on / off / toggle / get",
    "clockseconds_control": "Saatte saniye: on / off / toggle / get",
    "touchscreen_control": "Dokunmatik ekran: on / off / toggle / get",
    "capture_control": "Oyun kaydi (Game DVR): on / off / toggle / get",
    "mouseacc_control": "Fare ivmesi: on / off / toggle / get",
    "pointerfx_control": (
        "Imlec: vanish / iz / arka / tiklama / solak / ters / sonar / odak / golge"
    ),
    "autoplay_control": "Otomatik oynatma: on / off / toggle / get",
    "mono_control": "Mono ses: on / off / toggle / get",
    "rename_path": "Dosya veya klasor adini degistir",
    "duplicate_path": "Ayni klasorde kopya olustur",
    "reveal_in_explorer": "Explorer'da dosyayi goster",
    "copy_path_clipboard": "Tam yolu panoya kopyala",
    "sleep_workstation": "Bilgisayari uykuya al",
    "hibernate_workstation": "Bilgisayari hazirda beklet",
    "monitor_off": "Ekrani kapat",
    "shutdown_workstation": "Bilgisayari kapat (60 sn)",
    "restart_workstation": "Bilgisayari yeniden baslat (60 sn)",
    "abort_shutdown": "Bekleyen kapatmayi iptal et",
    "open_with": "Dosyayi belirtilen programla ac",
    "print_path": "Dosyayi yazdir",
    "file_info": "Dosya boyutu ve tarihi",
    "save_clipboard_image": "Panodaki resmi PNG kaydet",
    "create_shortcut": "Masaustune kisayol olustur",
    "empty_temp": "Kullanici TEMP klasorunu temizle",
    "disk_usage": "Disk bos/toplam alan",
    "copy_text_clipboard": "Metin dosyasini panoya kopyala",
}

TOOL_REQUIRED: dict[str, list[str]] = {
    "list_dir": ["path"],
    "read_file": ["path"],
    "write_file": ["path", "content"],
    "copy_path": ["source", "destination"],
    "move_path": ["source", "destination"],
    "delete_path": ["path"],
    "create_dir": ["path"],
    "search_files": ["root", "query"],
    "run_powershell": ["command"],
    "run_cmd": ["command"],
    "open_app": ["target"],
    "kill_process": ["pid"],
    "clipboard_write": ["text"],
    "clipboard_restore": ["index"],
    "remember": ["key", "value"],
    "schedule_task": ["instruction", "schedule_type", "schedule_value"],
    "cancel_scheduled_task": ["task_id"],
    "enable_scheduled_task": ["task_id"],
    "disable_scheduled_task": ["task_id"],
    "web_search": ["query"],
    "web_fetch": ["url"],
    "web_research": ["query"],
    "mouse_move": ["x", "y"],
    "mouse_scroll": ["amount"],
    "type_text": ["text"],
    "press_keys": ["keys"],
    "start_menu_search": ["query"],
    "activate_window": ["title"],
    "move_window": ["title", "x", "y"],
    "resize_window": ["title", "width", "height"],
    "window_action": ["title", "action"],
    "watch_folder": ["path", "instruction"],
    "watch_clipboard": ["instruction"],
    "click_text": ["text"],
    "find_on_screen": ["text"],
    "cancel_watch": ["watch_id"],
    "enable_watch": ["watch_id"],
    "disable_watch": ["watch_id"],
    "index_documents": ["path"],
    "search_documents": ["query"],
    "notify": ["message"],
    "remind": ["message"],
    "zip_path": ["path"],
    "unzip_path": ["path"],
    "volume_control": ["action"],
    "media_control": ["action"],
    "brightness_control": ["action"],
    "theme_control": ["action"],
    "wifi_control": ["action"],
    "bluetooth_control": ["action"],
    "nightlight_control": ["action"],
    "focus_control": ["action"],
    "privacy_control": ["target"],
    "battery_saver_control": ["action"],
    "nearby_share_control": ["action"],
    "airplane_control": ["action"],
    "explorer_control": ["target"],
    "accessibility_control": ["target"],
    "taskbar_control": ["target"],
    "display_control": ["mode"],
    "playback_control": ["target"],
    "touchpad_control": ["action"],
    "hotspot_control": ["action"],
    "powerplan_control": ["plan"],
    "appearance_control": ["target"],
    "notification_control": ["action"],
    "idle_control": ["target"],
    "gamemode_control": ["action"],
    "snippingkey_control": ["action"],
    "storage_sense_control": ["action"],
    "rotation_control": ["action"],
    "metered_control": ["action"],
    "snap_control": ["action"],
    "clockseconds_control": ["action"],
    "touchscreen_control": ["action"],
    "capture_control": ["action"],
    "mouseacc_control": ["action"],
    "pointerfx_control": ["target"],
    "autoplay_control": ["action"],
    "mono_control": ["action"],
    "rename_path": ["path", "new_name"],
    "duplicate_path": ["path"],
    "reveal_in_explorer": ["path"],
    "copy_path_clipboard": ["path"],
    "open_with": ["path", "app"],
    "print_path": ["path"],
    "file_info": ["path"],
    "create_shortcut": ["path"],
    "copy_text_clipboard": ["path"],
}


def _openai_parameters(model_cls: type[BaseModel], required: list[str] | None) -> dict[str, Any]:
    schema = model_cls.model_json_schema()
    props: dict[str, Any] = {}
    for key, spec in schema.get("properties", {}).items():
        if not isinstance(spec, dict):
            continue
        props[key] = {k: v for k, v in spec.items() if k not in ("title",)}
    out: dict[str, Any] = {"type": "object", "properties": props}
    req = list(required) if required is not None else list(schema.get("required") or [])
    if req:
        out["required"] = req
    return out


def build_tool_schemas() -> list[dict[str, Any]]:
    """Pydantic modellerinden Ollama/OpenAI function schemas."""
    built: list[dict[str, Any]] = []
    for name, model_cls in TOOL_ARG_MODELS.items():
        built.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": TOOL_DESCRIPTIONS.get(name, name),
                    "parameters": _openai_parameters(model_cls, TOOL_REQUIRED.get(name)),
                },
            }
        )
    return built


TOOL_SCHEMAS: list[dict[str, Any]] = build_tool_schemas()


def validate_tool_args(tool_name: str, args: dict) -> tuple[dict | None, str | None]:
    """LLM argumanlarini Pydantic ile dogrular ve normalize eder."""
    model_cls = TOOL_ARG_MODELS.get(tool_name)
    if model_cls is None:
        return None, f"Bilinmeyen arac: {tool_name}"
    try:
        validated = model_cls.model_validate(args or {})
        return validated.model_dump(), None
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(x) for x in first.get("loc", ()))
        msg = first.get("msg", "gecersiz deger")
        return None, f"Parametre hatasi ({loc}): {msg}"
