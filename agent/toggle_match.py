"""Sesle ayar cumleleri. Yeni anahtar = bu dosyaya bir satir; ayri parse fonksiyonu yok."""

from __future__ import annotations

import re
from dataclasses import dataclass

_SETTINGS_WORD = re.compile(r"(?i)ayarlar[iı]?")
_OFF = r"(?:kapat|kes|kapa)"
_ON = r"(?:ac|aç)"
_OFF_HIDE = r"(?:gizle|kapat|kes|kapa|hide)"
_ON_SHOW = r"(?:goster|göster|ac|aç|show)"
_OFF_HIDE2 = r"(?:kapat|kes|kapa|gizle|hide)"
_ON_SHOW2 = r"(?:ac|aç|goster|göster|show)"


@dataclass(frozen=True)
class Toggle:
    pattern: str
    tool: str
    target: str | None = None
    off: str | None = _OFF
    on: str | None = _ON
    off_value: str = "off"
    on_value: str = "on"
    bare: str | None = "on"
    status: str | None = "get"
    fold: bool = False
    field: str = "action"

    def match(self, text: str) -> list[tuple[str, dict]] | None:
        if self.off and re.match(rf"(?i)^{self.pattern}\s+{self.off}$", text):
            return self._call(self.off_value)
        if self.on and re.match(rf"(?i)^{self.pattern}\s+{self.on}$", text):
            return self._call(self.on_value)
        if self.fold:
            if self.bare is not None and re.match(
                rf"(?i)^{self.pattern}(?:\s+durumu)?$",
                text,
            ):
                return self._call(self.bare)
            return None
        if self.status is not None and re.match(rf"(?i)^{self.pattern}\s+durumu$", text):
            return self._call(self.status)
        if self.bare is not None and re.match(rf"(?i)^{self.pattern}$", text):
            return self._call(self.bare)
        return None

    def _call(self, value: str) -> list[tuple[str, dict]]:
        args: dict[str, str] = {}
        if self.target is not None:
            args["target"] = self.target
        args[self.field] = value
        return [(self.tool, args)]


@dataclass(frozen=True)
class Exact:
    pattern: str
    tool: str
    args: tuple[tuple[str, str], ...] = ()

    def match(self, text: str) -> list[tuple[str, dict]] | None:
        if re.match(rf"(?i)^{self.pattern}$", text):
            return [(self.tool, dict(self.args))]
        return None


Rule = Toggle | Exact


def match_rules(
    instruction: str,
    rules: tuple[Rule, ...],
    *,
    block_settings: bool = True,
) -> list[tuple[str, dict]] | None:
    text = (instruction or "").strip().rstrip("?.!")
    if not text:
        return None
    if block_settings and _SETTINGS_WORD.search(text):
        return None
    for rule in rules:
        hit = rule.match(text)
        if hit:
            return hit
    return None


def _fold(
    pattern: str,
    tool: str,
    target: str | None = None,
    *,
    off: str | None = _OFF,
    on: str | None = _ON,
    bare: str | None = "on",
) -> Toggle:
    """Kapat/ac ve yalniz cumle (durumu dahil) ayni degere gider."""
    return Toggle(
        pattern,
        tool,
        target,
        off=off,
        on=on,
        bare=bare,
        status=None,
        fold=True,
    )


ENERGY_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:pil\s+tasarrufu(?:nu)?|enerji\s+tasarrufu(?:nu)?|battery\s+saver)",
        "battery_saver_control",
    ),
    Toggle(
        r"(?:yak[iı]ndan\s+paylas(?:im)?|yakından\s+paylaş(?:ım)?|"
        r"yakin\s+paylasim|yakın\s+paylaşım|nearby\s+share)",
        "nearby_share_control",
    ),
    Toggle(r"(?:ucak\s+modu(?:nu)?|uçak\s+modu(?:nu)?|airplane\s+mode)", "airplane_control"),
)

_EXPL_OFF = _OFF_HIDE
_EXPL_ON = _ON_SHOW

EXPLORER_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:gizli\s+(?:dosyalar[iı]?|ogeler[iı]?|öğeler[iı]?)|hidden\s+files?)",
        "explorer_control",
        "hidden",
        off=_EXPL_OFF,
        on=_EXPL_ON,
    ),
    Toggle(
        r"(?:dosya\s+uzant[iı]lar[iı](?:n[iı])?|uzant[iı]lar[iı](?:n[iı])?|file\s+extensions?)",
        "explorer_control",
        "extensions",
        off=_EXPL_OFF,
        on=_EXPL_ON,
    ),
    Toggle(
        r"(?:masa[uü]st[uü]\s+simgeleri(?:ni)?|masaüstü\s+simgeleri(?:ni)?|desktop\s+icons?)",
        "explorer_control",
        "desktop",
        off=_EXPL_OFF,
        on=_EXPL_ON,
        bare="get",
    ),
    Toggle(
        r"(?:windows\s+pano(?:su)?(?:\s+ge[cç]mi[sş]i)?|pano\s+ozelligi|pano\s+özelliği|"
        r"win\s*\+?\s*v\s+ge[cç]mi[sş]i)",
        "explorer_control",
        "clipboard",
        off=r"(?:kapat|kes|kapa|gizle)",
        on=r"(?:ac|aç|goster|göster)",
    ),
    _fold(
        r"(?:kompakt\s+g[oö]r[uü]n[uü]m(?:[uü])?|gezgin\s+kompakt|kompakt\s+mod)",
        "explorer_control",
        "compact",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:[oö]nizleme\s+paneli(?:ni)?|gezgin\s+[oö]nizleme|preview\s+pane)",
        "explorer_control",
        "preview",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:[oö]ge\s+i[sş]aret\s+kutular[iı]|onay\s+kutular[iı]|"
        r"gezgin\s+kutucuklar[iı]|item\s+checkboxes)",
        "explorer_control",
        "checkbox",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    Exact(
        r"(?:gezgini?\s+bu\s+pc(?:\s+ile)?|gezgini?\s+bu\s+bilgisayar(?:la)?|"
        r"explorer\s+this\s+pc)\s+(?:kapat|kes|kapa)",
        "explorer_control",
        (("target", "launch"), ("action", "off")),
    ),
    Exact(
        r"(?:gezgini?\s+bu\s+pc(?:\s+ile)?|gezgini?\s+bu\s+bilgisayar(?:la)?|"
        r"explorer\s+this\s+pc)(?:\s+(?:ac|aç|ile\s+ac|ile\s+aç))?",
        "explorer_control",
        (("target", "launch"), ("action", "on")),
    ),
    Exact(
        r"(?:gezgini?\s+hizli\s+erisim(?:le)?|gezgini?\s+h[iı]zl[iı]\s+eri[sş]im(?:le)?|"
        r"explorer\s+quick\s+access)",
        "explorer_control",
        (("target", "launch"), ("action", "off")),
    ),
    _fold(
        r"(?:sistem\s+dosyalar[iı](?:n[iı])?|"
        r"korumal[iı]\s+(?:i[sş]letim\s+sistemi\s+)?dosyalar[iı](?:n[iı])?|"
        r"protected\s+(?:operating\s+system\s+)?files?|super\s*hidden)",
        "explorer_control",
        "superhidden",
        off=_EXPL_OFF,
        on=_EXPL_ON,
    ),
    _fold(
        r"(?:gezgin\s+men[uü](?:leri(?:ni)?|[sş][uü](?:n[uü])?)|"
        r"gezgin\s+men[uü]\s+[cç]ubu[gğ]u|always\s+show\s+menus)",
        "explorer_control",
        "menus",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:tam\s+sat[iı]r\s+se[cç](?:imi)?|gezgin\s+tam\s+sat[iı]r|full\s+row\s+select)",
        "explorer_control",
        "row",
    ),
    _fold(
        r"(?:klas[oö]r\s+ipu[cç]lar[iı](?:n[iı])?|gezgin\s+ipu[cç]lar[iı]|info\s+tips?)",
        "explorer_control",
        "tips",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:silme\s+onay[iı](?:n[iı])?|silmeden\s+[oö]nce\s+sor|delete\s+confirmation)",
        "explorer_control",
        "confirm",
    ),
    _fold(
        r"(?:gezgin\s+ayr[iı]\s+s[uü]re[cç]|klas[oö]rleri\s+ayr[iı]\s+s[uü]re[cç]te|"
        r"separate\s+process)",
        "explorer_control",
        "separate",
    ),
    _fold(
        r"(?:s[iı]k[iı][sş]t[iı]r[iı]lm[iı][sş]\s+renk|"
        r"s[iı]k[iı][sş]t[iı]r[iı]lm[iı][sş]\s+dosyalar[iı]\s+renklendir|"
        r"compressed\s+color)",
        "explorer_control",
        "compcolor",
    ),
    _fold(
        r"(?:son\s+dosyalar[iı](?:n[iı])?(?:\s+goster)?|"
        r"h[iı]zl[iı]\s+eri[sş]imde\s+son\s+dosyalar|show\s+recent\s+files)",
        "explorer_control",
        "recent",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:s[iı]k\s+kullan[iı]lan\s+klas[oö]rler(?:[iı])?(?:\s+goster)?|"
        r"s[iı]k\s+kullan[iı]lanlar[iı]\s+goster|frequently\s+used\s+folders?)",
        "explorer_control",
        "frequent",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:gezginde\s+a[cç][iı]k\s+klas[oö]r[uü]\s+geni[sş]let|"
        r"gezgin\s+a[gğ]ac[iı]\s+geni[sş]let|expand\s+to\s+current\s+folder)",
        "explorer_control",
        "navexpand",
    ),
    _fold(
        r"(?:gezginde\s+t[uü]m\s+klas[oö]rler|"
        r"gezgin\s+a[gğ]ac[iı]nda\s+t[uü]m\s+klas[oö]rler|show\s+all\s+folders)",
        "explorer_control",
        "allfolders",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    Exact(
        r"hide\s+empty\s+drives",
        "explorer_control",
        (("target", "emptydrives"), ("action", "off")),
    ),
    _fold(
        r"(?:bo[sş]\s+s[uü]r[uü]c[uü]ler(?:[iı])?|empty\s+drives?)",
        "explorer_control",
        "emptydrives",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:simge\s+g[oö]lgesi(?:ni)?|masa[uü]st[uü]\s+simge\s+g[oö]lgesi|icon\s+label\s+shadow)",
        "explorer_control",
        "iconshadow",
    ),
    _fold(
        r"(?:payla[sş][iı]m\s+sihirbaz[iı](?:n[iı])?|sharing\s+wizard)",
        "explorer_control",
        "sharewizard",
    ),
    _fold(
        r"(?:yar[iı]\s+saydam\s+se[cç]im|saydam\s+se[cç]im|translucent\s+selection)",
        "explorer_control",
        "alphasel",
    ),
    _fold(
        r"(?:gezgin\s+k[uü][cç][uü]k\s+resimler(?:[iı])?|"
        r"klas[oö]r\s+k[uü][cç][uü]k\s+resimleri|thumbnails?)",
        "explorer_control",
        "thumbs",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:k[iı]sayol\s+oku(?:nu)?|dosya\s+t[uü]r[uü]\s+katman[iı]|overlay\s+icons?)",
        "explorer_control",
        "overlay",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:gezgini?\s+a[cç][iı]l[iı][sş]ta\s+geri\s+y[uü]kle|"
        r"[oö]nceki\s+klas[oö]r\s+pencereleri|restore\s+previous\s+folder\s+windows)",
        "explorer_control",
        "persist",
    ),
)

A11Y_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:anlatici(?:y[iı])?|anlatıcı(?:yı)?|narrator)",
        "accessibility_control",
        "narrator",
        off=r"(?:kapat|kes|kapa|durdur)",
    ),
    Toggle(
        r"(?:y[uü]ksek\s+kontrast(?:[iı])?|high\s+contrast)",
        "accessibility_control",
        "contrast",
    ),
    Toggle(
        r"(?:yapiskan\s+tu[sş]lar(?:[iı])?|yapışkan\s+tuşlar(?:ı)?|sticky\s+keys?)",
        "accessibility_control",
        "sticky",
    ),
    Toggle(
        r"(?:s[uü]zme\s+tu[sş]lar(?:[iı])?|filtre\s+tu[sş]lar(?:[iı])?|filter\s+keys?)",
        "accessibility_control",
        "filter",
    ),
    Toggle(
        r"(?:degistirme\s+tu[sş]lar(?:[iı])?|de[gğ]i[sş]tirme\s+tu[sş]lar(?:[iı])?|"
        r"toggle\s+keys?)",
        "accessibility_control",
        "togglekeys",
    ),
    Toggle(
        r"(?:fare\s+tu[sş]lar(?:[iı])?|mouse\s+keys?|numara\s+tu[sş]lar[iı]yla\s+fare)",
        "accessibility_control",
        "mousekeys",
    ),
    Toggle(
        r"(?:b[uü]y[uü]te[cç]i(?:ni)?|magnifier(?:['’]?i)?)",
        "accessibility_control",
        "magnifier",
        off=r"(?:kapat|kes|kapa|durdur)",
        bare=None,
    ),
    Toggle(
        r"(?:renk\s+filtresi(?:ni)?|renkleri\s+ters\s+[cç]evir|color\s+filter)",
        "accessibility_control",
        "colorfilter",
    ),
    _fold(
        r"(?:num\s*lock\s+a[cç][iı]l[iı][sş]ta|numlock\s+a[cç][iı]l[iı][sş]ta|"
        r"num\s*lock\s+ba[sş]lang[iı][cç]ta|numlock\s+on\s+startup)",
        "accessibility_control",
        "numlock",
    ),
    _fold(
        r"(?:g[oö]rsel\s+ses(?:ler(?:[iı])?)?|sesleri\s+g[oö]ster|show\s+sounds?)",
        "accessibility_control",
        "showsounds",
    ),
    _fold(
        r"(?:otomatik\s+d[uü]zeltme(?:yi)?|yaz[iı]m\s+d[uü]zeltme|auto\s*correct)",
        "accessibility_control",
        "autocorrect",
    ),
    _fold(
        r"(?:yaz[iı]\s+[oö]nerileri(?:ni)?|metin\s+[oö]nerileri|text\s+prediction)",
        "accessibility_control",
        "predict",
    ),
    _fold(
        r"(?:[cç]ift\s+bo[sş]luk\s+nokta|[cç]ift\s+bo[sş]lukla\s+nokta|double\s+space\s+period)",
        "accessibility_control",
        "dblspace",
    ),
)

_BAR = r"(?:gorev\s+[cç]ubu[gğ]u(?:nu)?|görev\s+çubuğu(?:nu)?|taskbar)"

TASKBAR_RULES: tuple[Rule, ...] = (
    Exact(
        rf"(?:{_BAR}\s+(?:gizle|otomatik\s+gizle)|otomatik\s+gizle)",
        "taskbar_control",
        (("target", "autohide"), ("action", "on")),
    ),
    Toggle(
        _BAR,
        "taskbar_control",
        "autohide",
        off=r"(?:goster|göster|sabitle)",
        on=None,
        off_value="off",
        bare="get",
    ),
    Toggle(
        r"(?:widget\s+d[uü][gğ]mesi(?:ni)?|widget\s+butonu(?:nu)?)",
        "taskbar_control",
        "widgets",
        off=r"(?:gizle|kapat|kes|kapa)",
        on=r"(?:goster|göster|ac|aç)",
        bare="get",
        status=None,
    ),
    Toggle(
        r"(?:arama\s+kutusu(?:nu)?|gorev\s+[cç]ubu[gğ]u\s+aramas[iı]|search\s+box)",
        "taskbar_control",
        "search",
        off=r"(?:gizle|kapat|kes|kapa)",
        on=r"(?:goster|göster|ac|aç)",
        bare="get",
        status=None,
    ),
    Toggle(
        r"(?:g[oö]rev\s+g[oö]r[uü]n[uü]m[uü]\s+d[uü][gğ]mesi(?:ni)?|"
        r"g[oö]rev\s+g[oö]r[uü]n[uü]m[uü]\s+butonu(?:nu)?|task\s+view\s+button)",
        "taskbar_control",
        "taskview",
        off=r"(?:gizle|kapat|kes|kapa)",
        on=r"(?:goster|göster|ac|aç)",
        bare="get",
        status=None,
    ),
    Toggle(
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u(?:nu)?\s+birle[sş]tir(?:me(?:yi)?)?|"
        r"simgeleri\s+birle[sş]tir|taskbar\s+combine)",
        "taskbar_control",
        "combine",
        bare="on",
        status=None,
    ),
    Exact(
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u(?:nu)?\s+ortala|taskbar\s+center)",
        "taskbar_control",
        (("target", "align"), ("action", "center")),
    ),
    Exact(
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u(?:nu)?\s+sola(?:\s+(?:al|h[iı]zala))?|taskbar\s+left)",
        "taskbar_control",
        (("target", "align"), ("action", "left")),
    ),
    Toggle(
        r"(?:g[oö]rev\s+[cç]ubu[gğ]unda\s+(?:bitir|sonland[iı]r)|end\s+task)",
        "taskbar_control",
        "endtask",
        bare="on",
        status=None,
    ),
    _fold(
        r"(?:copilot\s+d[uü][gğ]mesi(?:ni)?|copilot\s+butonu(?:nu)?|"
        r"g[oö]rev\s+[cç]ubu[gğ]u\s+copilot|copilot\s+taskbar)",
        "taskbar_control",
        "copilot",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:dokunmatik\s+klavye\s+d[uü][gğ]mesi(?:ni)?|"
        r"dokunmatik\s+klavye\s+butonu(?:nu)?|"
        r"g[oö]rev\s+[cç]ubu[gğ]unda\s+dokunmatik\s+klavye|touch\s+keyboard\s+button)",
        "taskbar_control",
        "touchkb",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:kalem\s+d[uü][gğ]mesi(?:ni)?|kalem\s+butonu(?:nu)?|"
        r"windows\s+ink\s+d[uü][gğ]mesi(?:ni)?|pen\s+button)",
        "taskbar_control",
        "pen",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:sohbet\s+d[uü][gğ]mesi(?:ni)?|chat\s+d[uü][gğ]mesi(?:ni)?|"
        r"teams\s+d[uü][gğ]mesi(?:ni)?|g[oö]rev\s+[cç]ubu[gğ]u\s+sohbet|taskbar\s+chat)",
        "taskbar_control",
        "chat",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u\s+animasyonu(?:nu)?|taskbar\s+animation)",
        "taskbar_control",
        "tbanim",
    ),
)

APPEARANCE_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:[sş]effafl[iı]k(?:[iı])?|transparency)",
        "appearance_control",
        "transparency",
        status=None,
    ),
    Toggle(
        r"(?:animasyonlar(?:[iı])?|animasyon)",
        "appearance_control",
        "animation",
        bare="get",
        status=None,
    ),
    _fold(
        r"(?:kayd[iı]rma\s+[cç]ubuklar[iı](?:n[iı])?|scrollbars?|her zaman\s+kayd[iı]rma)",
        "appearance_control",
        "scrollbar",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(
        r"(?:pencere\s+sallama(?:y[iı])?|aero\s+shake|shake\s+to\s+minimize)",
        "appearance_control",
        "shake",
    ),
    _fold(
        r"(?:aero\s+peek|pencere\s+peek|g[oö]rev\s+[cç]ubu[gğ]u\s+peek|desktop\s+peek)",
        "appearance_control",
        "peek",
    ),
    _fold(
        r"(?:baslik\s+rengi|ba[sş]l[iı]k\s+rengi|baslik\s+[cç]ubugu\s+rengi|"
        r"title\s+bar\s+(?:color|accent))",
        "appearance_control",
        "accent",
    ),
    _fold(
        r"(?:s[uü]r[uü]klerken\s+i[cç]erik|pencereyi\s+s[uü]r[uü]klerken\s+g[oö]ster|"
        r"drag\s+full\s+windows)",
        "appearance_control",
        "drag",
    ),
    _fold(
        r"(?:ekran\s+koruyucu\s+kilidi(?:ni)?|screen\s*saver\s+(?:password|secure))",
        "appearance_control",
        "sssecure",
    ),
    _fold(
        r"(?:ekran\s+koruyucu(?:yu|su)?|screen\s*saver)",
        "appearance_control",
        "screensaver",
    ),
    _fold(
        r"(?:eri[sş]im\s+alt\s+[cç]izgileri(?:ni)?|klavye\s+ipu[cç]lar[iı](?:n[iı])?|"
        r"keyboard\s+cues?)",
        "appearance_control",
        "cues",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    _fold(r"(?:sistem\s+bip(?:i)?|bip\s+sesi(?:ni)?|system\s+beep)", "appearance_control", "beep"),
    _fold(
        r"(?:cleartype|yaz[iı]\s+yumusatma(?:y[iı])?|yaz[iı]\s+tipi\s+yumusatma|font\s+smoothing)",
        "appearance_control",
        "cleartype",
    ),
    _fold(
        r"(?:pencere\s+g[oö]lgesi(?:ni)?|pencere\s+g[oö]lgeleri(?:ni)?|drop\s+shadow)",
        "appearance_control",
        "shadow",
    ),
    _fold(
        r"(?:[uü]zerine\s+gelince\s+alt[iı]n[iı]\s+[cç]iz|gezgin\s+vurgu|hot\s+tracking)",
        "appearance_control",
        "hottrack",
    ),
    _fold(r"(?:men[uü]\s+animasyonu(?:nu)?|menu\s+animation)", "appearance_control", "menuanim"),
    _fold(
        r"(?:a[cç][iı]l[iı]r\s+kutu\s+animasyonu(?:nu)?|combo\s+animasyonu|combo\s*box\s+animation)",
        "appearance_control",
        "comboanim",
    ),
    _fold(
        r"(?:ipucu\s+animasyonu(?:nu)?|ipucu\s+animasyonlar[iı]|tooltip\s+animation)",
        "appearance_control",
        "tooltipanim",
    ),
    _fold(
        r"(?:se[cç]im\s+solmas[iı]|se[cç]im\s+soldurma|selection\s+fade)",
        "appearance_control",
        "selfade",
    ),
    _fold(
        r"(?:liste\s+yumusak\s+kayd[iı]rma|yumusak\s+kayd[iı]rma|smooth\s+scroll(?:ing)?)",
        "appearance_control",
        "smoothscroll",
    ),
    _fold(
        r"(?:ipucu\s+soldurma(?:y[iı])?|ipucu\s+solmas[iı]|tooltip\s+fade)",
        "appearance_control",
        "tooltipfade",
    ),
    _fold(
        r"(?:men[uü]\s+soldurma(?:y[iı])?|men[uü]\s+solmas[iı]|menu\s+fade)",
        "appearance_control",
        "menufade",
    ),
    _fold(r"(?:d[uü]z\s+men[uü]ler(?:[iı])?|flat\s+menus?)", "appearance_control", "flatmenu"),
    _fold(
        r"(?:pencere\s+i[cç]i\s+animasyon(?:u(?:nu)?)?|client\s+area\s+animation)",
        "appearance_control",
        "clientanim",
    ),
)

POINTERFX_RULES: tuple[Rule, ...] = (
    _fold(
        r"(?:yazarken\s+imle[cç]i(?:ni)?\s+gizle|yazarken\s+i[sş]aret[cç]iyi(?:ni)?\s+gizle|"
        r"hide\s+pointer\s+while\s+typing)",
        "pointerfx_control",
        "vanish",
    ),
    _fold(
        r"(?:fare\s+izi(?:ni)?|imle[cç]\s+izi(?:ni)?|pointer\s+trails?)",
        "pointerfx_control",
        "trails",
    ),
    _fold(
        r"(?:arka\s+pencerede\s+kayd[iı]r(?:ma)?|"
        r"etkin\s+olmayan\s+pencerede\s+kayd[iı]r(?:ma)?|inactive\s+scroll)",
        "pointerfx_control",
        "inactive",
    ),
    _fold(r"(?:t[iı]klama\s+kilidi(?:ni)?|click\s*lock)", "pointerfx_control", "clicklock"),
    _fold(
        r"(?:solak\s+(?:fare|mouse)|"
        r"fare\s+d[uü][gğ]melerini(?:\s+(?:de[gğ]i[sş]tir|ters\s+[cç]evir))?|"
        r"swap\s+mouse\s+buttons?)",
        "pointerfx_control",
        "swap",
    ),
    _fold(
        r"(?:do[gğ]al\s+kayd[iı]rma(?:y[iı])?|"
        r"(?:fare\s+)?tekerle[gğ]i(?:ni)?\s+ters(?:\s+[cç]evir)?|"
        r"reverse\s+scroll|natural\s+scroll)",
        "pointerfx_control",
        "reverse",
    ),
    _fold(
        r"(?:fare\s+sonar[iı](?:n[iı])?|imleci\s+bul|ctrl\s+ile\s+imle[cç]|mouse\s+sonar)",
        "pointerfx_control",
        "sonar",
    ),
    _fold(
        r"(?:[uü]zerine\s+gelince\s+odakla|fare\s+ile\s+odak|pencere\s+[uü]zerine\s+odak|"
        r"active\s+window\s+tracking|x[\s-]?mouse)",
        "pointerfx_control",
        "hover",
    ),
    _fold(r"(?:imle[cç]\s+g[oö]lgesi(?:ni)?|cursor\s+shadow)", "pointerfx_control", "cursorshadow"),
)

TOUCHPAD_RULES: tuple[Rule, ...] = (
    _fold(
        r"(?:dokunmatik\s+pad(?:i)?|touchpad)",
        "touchpad_control",
        bare="get",
    ),
)
HOTSPOT_RULES: tuple[Rule, ...] = (
    _fold(r"(?:mobil\s+hotspot|hotspot|internet\s+payla[sş])", "hotspot_control"),
)
GAMEMODE_RULES: tuple[Rule, ...] = (
    Toggle(r"(?:oyun\s+modu(?:nu)?|game\s+mode)", "gamemode_control"),
)
SNIPPING_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:print\s*screen(?:\s+tu[sş]u)?(?:\s+kesme(?:\s+arac[iı])?)?|"
        r"ekran\s+al[iı]nt[iı]s[iı]\s+tu[sş]u|print\s*screen\s+k[iı]rpma)",
        "snippingkey_control",
    ),
)
STORAGE_RULES: tuple[Rule, ...] = (
    Toggle(r"(?:depolama\s+alg[iı]s[iı](?:n[iı])?|storage\s+sense)", "storage_sense_control"),
)
ROTATION_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:d[oö]nd[uü]rme\s+kilidi(?:ni)?|rotation\s+lock|"
        r"ekran(?:[iı])?\s+dondur(?:me)?(?:\s+kilidi)?)",
        "rotation_control",
    ),
)
METERED_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:[oö]l[cç][uü]l[uü]\s+ba[gğ]lant[iı]|wifi\s+kota(?:s[iı])?|kota\s+wifi|"
        r"metered\s+(?:wifi|connection))",
        "metered_control",
    ),
)
SNAP_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:pencere\s+yapistirma|pencere\s+yapıştırma|pencereleri\s+oturt|"
        r"snap\s+pencereleri|pencere\s+yakalama)",
        "snap_control",
    ),
    Exact(r"snap\s+(?:kapat|kes|kapa)", "snap_control", (("action", "off"),)),
    Exact(r"snap\s+(?:ac|aç)", "snap_control", (("action", "on"),)),
)
CLOCK_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:saat\s+saniye(?:si(?:ni)?)?|saatte\s+saniye|saniyeyi\s+goster|saniyeyi\s+göster|"
        r"show\s+seconds)",
        "clockseconds_control",
        off=_OFF_HIDE2,
        on=_ON_SHOW2,
    ),
    Exact(r"saniyeyi\s+(?:gizle|kapat)", "clockseconds_control", (("action", "off"),)),
)
TOUCHSCREEN_RULES: tuple[Rule, ...] = (
    _fold(r"(?:dokunmatik\s+ekran(?:[iı])?|touch\s*screen)", "touchscreen_control", bare="get"),
)
CAPTURE_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:oyun\s+kayd[iı](?:n[iı])?|arkaplan\s+kayd[iı]|game\s+dvr|xbox\s+kay[iı]t)",
        "capture_control",
    ),
)
MOUSEACC_RULES: tuple[Rule, ...] = (
    Toggle(
        r"(?:fare\s+ivmesi(?:ni)?|mouse\s+acceleration|fare\s+h[iı]zland[iı]rma)",
        "mouseacc_control",
    ),
)
AUTOPLAY_RULES: tuple[Rule, ...] = (
    _fold(r"(?:otomatik\s+oynatma(?:y[iı])?|autoplay)", "autoplay_control"),
)
MONO_RULES: tuple[Rule, ...] = (
    _fold(r"(?:mono\s+ses(?:i)?|tek\s+kanal\s+ses(?:i)?|mono\s+audio)", "mono_control"),
)

RULE_GROUPS: tuple[tuple[Rule, ...], ...] = (
    ENERGY_RULES,
    EXPLORER_RULES,
    A11Y_RULES,
    TASKBAR_RULES,
    APPEARANCE_RULES,
    POINTERFX_RULES,
    TOUCHPAD_RULES,
    HOTSPOT_RULES,
    GAMEMODE_RULES,
    SNIPPING_RULES,
    STORAGE_RULES,
    ROTATION_RULES,
    METERED_RULES,
    SNAP_RULES,
    CLOCK_RULES,
    TOUCHSCREEN_RULES,
    CAPTURE_RULES,
    MOUSEACC_RULES,
    AUTOPLAY_RULES,
    MONO_RULES,
)
