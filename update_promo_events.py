#!/usr/bin/env python3
"""Discover and recheck dated events from approved public official pages."""
from __future__ import annotations

import calendar
import concurrent.futures
import datetime as dt
import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from safe_runtime import (atomic_write_json, diagnostic_exception, env_int,
                          normalize_public_https_redirect, require_public_https,
                          safe_read_text, validate_public_https_url)

import multi_route_event_discovery
import supplementary_discovery
import tcg_game_registry

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "promo_events.json"
EVENT_DAY_ZONE = dt.timezone(dt.timedelta(hours=9))


def event_today(now: dt.datetime | None = None) -> dt.date:
    """Use one KST business day for event parsing, collection and publication."""
    stamp = now if now is not None else dt.datetime.now(EVENT_DAY_ZONE)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("event day requires a timezone-aware timestamp")
    return stamp.astimezone(EVENT_DAY_ZONE).date()

ALLOWED = {
    "www.pokemon-card.com", "www.30th.pokemon-card.com",
    "pokemon.co.jp", "www.pokemon.co.jp",
    "pokemoncard.co.kr", "www.pokemoncard.co.kr", "new.pokemonkorea.co.kr",
    "pokemonkorea.co.kr", "www.pokemonkorea.co.kr",
    "onepiece-cardgame.kr", "www.onepiece-cardgame.kr",
    "www.onepiece-cardgame.com", "en.onepiece-cardgame.com",
    "cp.onepiece-cardgame.com", "one-piece.com", "www.one-piece.com",
    "shop.bandainamco-am.com", "playgo.bandainamcokorea.co.kr", "www.pokemon.com",
    "naruto-cardgame.com", "www.naruto-cardgame.com",
    "naruto-official.com", "www.naruto-official.com",
    "kobis.or.kr", "www.kobis.or.kr",
    "cjnews.cj.net",
    "daewonmedia.com", "www.daewonmedia.com",
    "seoulmediacomics.com", "www.seoulmediacomics.com",
    "tw.portal-pokemon.com", "hk.portal-pokemon.com", "sg.portal-pokemon.com",
    "my.portal-pokemon.com", "ph.portal-pokemon.com", "th.portal-pokemon.com",
    "id.portal-pokemon.com", "pokemongo.com", "www.pokemongo.com",
}

def _registry_official_hosts(registry=None) -> set[str]:
    if registry is None:
        try:
            registry = tcg_game_registry.load_registry(ROOT)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return set()
    hosts: set[str] = set()
    for row in registry.get("games", []):
        if not isinstance(row, dict):
            continue
        source = str(row.get("official_source") or "").strip()
        host = (urllib.parse.urlsplit(source).hostname or "").lower()
        if not host:
            continue
        hosts.add(host)
        hosts.add(host[4:] if host.startswith("www.") else "www." + host)
    return hosts

_CORE_ALLOWED = frozenset(ALLOWED)
ALLOWED.update(_registry_official_hosts())
OFFICIAL_SOCIAL_HOSTS = {"x.com", "www.x.com"}
OFFICIAL_SOCIAL_POSTS = {("smg_comic", "2081560207646441942")}
FETCH_ALLOWED = ALLOWED | OFFICIAL_SOCIAL_HOSTS
POKEMON_KR_HOME = "https://pokemonkorea.co.kr/"
POKEMON_KR_NEWS = "https://pokemonkorea.co.kr/news/2"
POKEMON_KR_VERIFIED_DETAIL_REPLACEMENTS = {
    # Exact same-event proof confirmed on the current Pokémon Korea official site.
    # Legacy card ID 969 is NOT numerically related to news ID 21301, so this
    # mapping is explicit rather than inferred.
    "https://pokemoncard.co.kr/card/969": "https://pokemonkorea.co.kr/news/2/21301",
    "https://www.pokemoncard.co.kr/card/969": "https://pokemonkorea.co.kr/news/2/21301",
    "https://new.pokemonkorea.co.kr/card/969": "https://pokemonkorea.co.kr/news/2/21301",
}
INDEXES = (
    ("KR", "원피스 카드", "https://onepiece-cardgame.kr/events.do"),
    ("KR", "원피스 카드", "https://onepiece-cardgame.kr/topics.do"),
    ("KR", "포켓몬 카드", POKEMON_KR_NEWS),
    ("KR", "나루토 카드", "https://www.naruto-cardgame.com/asia-en/"),
    ("JP", "포켓몬 카드", "https://www.pokemon-card.com/info/"),
    ("JP", "포켓몬 카드", "https://www.pokemon.co.jp/info/"),
    ("JP", "원피스 카드", "https://www.onepiece-cardgame.com/events/"),
    ("JP", "원피스 카드", "https://one-piece.com/news/index.html"),
    ("US", "원피스 카드", "https://en.onepiece-cardgame.com/events/"),
    ("US", "포켓몬 카드", "https://www.pokemon.com/us/play-pokemon"),
    ("ASIA", "포켓몬 카드", "https://tw.portal-pokemon.com/30th/?lang=en"),
    ("ASIA", "포켓몬 카드", "https://hk.portal-pokemon.com/30th/?lang=en"),
    ("ASIA", "포켓몬 카드", "https://sg.portal-pokemon.com/30th/"),
    ("ASIA", "포켓몬 카드", "https://my.portal-pokemon.com/30th/"),
    ("ASIA", "포켓몬 카드", "https://ph.portal-pokemon.com/30th/"),
    ("ASIA", "포켓몬 카드", "https://th.portal-pokemon.com/30th/?lang=en"),
    ("ASIA", "포켓몬 카드", "https://id.portal-pokemon.com/30th/?lang=en"),
    ("JP", "나루토 카드", "https://www.naruto-cardgame.com/jp/"),
    ("JP", "나루토 카드", "https://naruto-official.com/news/"),
    # English is a publication language, not evidence of a US venue.
    ("JP", "나루토 카드", "https://naruto-official.com/en/news/"),
    ("US", "나루토 카드", "https://www.naruto-cardgame.com/en/"),
)
GAMES = ("포켓몬 카드", "원피스 카드", "나루토 카드")
CORE_REGIONS = ("KR", "JP", "US")
REGIONS = CORE_REGIONS
EVENT_REGIONS = CORE_REGIONS + ("ASIA",)
EVENT_SCOPE_PAIRS = tuple((game, region) for game in GAMES for region in CORE_REGIONS) + (("포켓몬 카드", "ASIA"),)

def _registry_event_config(registry=None, allowed=None):
    """Return safe official discovery roots for non-core registry games.

    A multi-region publisher root is recorded as GLOBAL instead of duplicating
    one page into several country buckets. Only direct official HTTPS roots from
    the reviewed registry are added.
    """
    if registry is None:
        try:
            registry = tcg_game_registry.load_registry(ROOT)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return (), (), ()
    allowed = ALLOWED if allowed is None else allowed
    indexes = []
    games = []
    regions = []
    for row in registry.get("games", []):
        if not isinstance(row, dict) or row.get("id") in tcg_game_registry.CORE_IDS:
            continue
        # WATCH remains a candidate for registry review, not a blocking live
        # official-event source. It becomes eligible only after promotion.
        if row.get("state") != "promoted":
            continue
        caps = row.get("capabilities") if isinstance(row.get("capabilities"), dict) else {}
        if caps.get("promo") is not True:
            continue
        game = str(row.get("promo_value") or row.get("label_ko") or row.get("canonical") or "").strip()
        source = str(row.get("official_source") or "").strip()
        parsed = urllib.parse.urlsplit(source)
        host = (parsed.hostname or "").lower()
        if not game or parsed.scheme != "https" or host not in allowed:
            continue
        # Event discovery starts from the official site root, not a products-only
        # URL, so navigation links can expose event/tournament/promo pages.
        root_source = urllib.parse.urlunsplit(("https", parsed.netloc, "/", "", ""))
        # The reviewed Lorcana challenge page is an official, dated event
        # source; avoid the unstable homepage redirect seen as HTTP 500.
        # A failed official page is still an error (never silently accepted).
        if row.get("id") == "lorcana" and host == "www.disneylorcana.com":
            root_source = "https://www.disneylorcana.com/en-US/play/lorcana-challenge"
        configured = [str(x) for x in (row.get("regions") or []) if str(x) in {"KR", "JP", "US", "ASIA"}]
        region = configured[0] if len(configured) == 1 else "GLOBAL"
        indexes.append((region, game, root_source))
        games.append(game)
        regions.append(region)
    return tuple(indexes), tuple(games), tuple(regions)

_CORE_EVENT_GAMES = GAMES
_CORE_EVENT_REGIONS = EVENT_REGIONS


def current_validation_scope(root: Path = ROOT):
    """Read one current registry for a batch; never mutate collector globals."""
    try:
        registry = tcg_game_registry.load_registry(root)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        registry = {}
    hosts = _CORE_ALLOWED | _registry_official_hosts(registry)
    _, games, regions = _registry_event_config(registry, hosts)
    return (frozenset((*_CORE_EVENT_GAMES, *games)),
            frozenset((*_CORE_EVENT_REGIONS, *regions)),
            frozenset(hosts | OFFICIAL_SOCIAL_HOSTS))


_REGISTRY_INDEXES, _REGISTRY_GAMES, _REGISTRY_REGIONS = _registry_event_config()
INDEXES = tuple(dict.fromkeys((*INDEXES, *_REGISTRY_INDEXES)))
GAMES = tuple(dict.fromkeys((*GAMES, *_REGISTRY_GAMES)))
EVENT_REGIONS = tuple(dict.fromkeys((*EVENT_REGIONS, *_REGISTRY_REGIONS)))
EVENT_SCOPE_PAIRS = tuple(dict.fromkeys((*EVENT_SCOPE_PAIRS, *((game, region) for region, game, _ in _REGISTRY_INDEXES))))
DATE_PRECISIONS = {"day", "month", "season", "start-only", "unannounced"}
ARCHIVE_GRACE_DAYS = 5
OFFICIAL_SOURCE_REPLACEMENTS = {
    "https://pokemonkorea.co.kr/2026_battle_tournament3":
        POKEMON_KR_NEWS,
    "https://pokemonkorea.co.kr/2026_battle_tournament3/menu800":
        POKEMON_KR_NEWS,
    "https://pokemonkorea.co.kr/": POKEMON_KR_NEWS,
    "https://www.pokemonkorea.co.kr/": POKEMON_KR_NEWS,
}

def canonical_pokemon_kr_card_url(value: str) -> str:
    """Use the verified same-company Pokémon Korea card alias for KR card pages.

    GitHub-hosted collectors have observed HTTP 410 from some pokemoncard.co.kr
    routes while the same current 2026 content remains available from
    new.pokemonkorea.co.kr. Only this exact Pokémon Korea alias is allowed.
    """
    value = str(value or "")
    exact = POKEMON_KR_VERIFIED_DETAIL_REPLACEMENTS.get(value.rstrip("/"))
    if exact:
        return exact
    generic = {
        "https://pokemoncard.co.kr/",
        "https://www.pokemoncard.co.kr/",
        "https://pokemoncard.co.kr/main",
        "https://www.pokemoncard.co.kr/main",
        "https://pokemoncard.co.kr/card",
        "https://www.pokemoncard.co.kr/card",
        "https://new.pokemonkorea.co.kr/card",
        "https://new.pokemonkorea.co.kr/card/",
    }
    if value.rstrip("/") in {item.rstrip("/") for item in generic}:
        return POKEMON_KR_NEWS
    # Numeric legacy detail IDs cannot be translated to pokemonkorea.co.kr news IDs.
    # Keep the original source for provenance; check_existing() performs the
    # same-company news-index fallback only after a confirmed 404/410.
    return value



# 한국 영화 정보는 "없음"으로 숨기지 않고, 한국 공식/공공 출처에서
# 개봉일이 확인될 때까지 명시적인 추적 카드로 유지한다.
# 확인되지 않은 날짜를 임의 생성하지 않는 것이 원칙이다.
KR_MOVIE_TRACKERS = (
    {
        "game": "포켓몬 카드", "region": "KR", "category": "movie",
        "name_ko": "한국 포켓몬 영화·극장판 개봉 확인",
        "name_native": "Pokémon Movie Korea Release Watch",
        "start_date": "2026-08-23", "end_date": "2027-12-31", "claim_deadline": "2027-12-31",
        "reward": "한국 극장 개봉·재개봉·특별상영 일정이 공식 발표되면 날짜와 극장 정보를 표시",
        "condition": "포켓몬코리아 및 KOBIS 기준. 현재 확인 가능한 2026년 한국 신작 극장 개봉일은 공식 발표되지 않아 임의 날짜를 만들지 않음.",
        "location": "대한민국", "status": "한국 개봉일 미발표",
        "source": POKEMON_KR_NEWS,
        "collection_source": POKEMON_KR_NEWS,
        "verification_source": "https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieList.do",
        "tracking_only": True,
    },
    {
        "game": "원피스 카드", "region": "KR", "category": "movie",
        "name_ko": "한국 원피스 극장판 개봉 확인",
        "name_native": "ONE PIECE Movie Korea Release Watch",
        "start_date": "2026-08-23", "end_date": "2027-12-31", "claim_deadline": "2027-12-31",
        "reward": "한국 극장 개봉·재개봉·특별상영 일정이 확정되면 개봉일·배급 정보를 표시",
        "condition": "대원미디어(국내 원피스 IP 사업)와 KOBIS 기준. 현재 확인 가능한 2026년 한국 신작 극장판 개봉일은 공식 발표되지 않음.",
        "location": "대한민국", "status": "한국 개봉일 미발표",
        "source": "https://daewonmedia.com/business",
        "verification_source": "https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieList.do",
        "tracking_only": True,
    },
    {
        "game": "나루토 카드", "region": "KR", "category": "movie",
        "name_ko": "한국 나루토 영화 개봉 확인",
        "name_native": "NARUTO Film Korea Release Watch",
        "start_date": "2026-08-23", "end_date": "2027-12-31", "claim_deadline": "2027-12-31",
        "reward": "실사 영화 또는 애니 극장판의 한국 개봉·배급 일정이 확정되면 한국 일정 표시",
        "condition": "NARUTO 공식 제작 발표와 KOBIS 한국 개봉 등록을 교차 확인. 실사 영화는 제작 진행 중이지만 한국 개봉일은 아직 공식 발표되지 않음.",
        "location": "대한민국", "status": "한국 개봉일 미발표",
        "source": "https://naruto-official.com/en/news/01_2649",
        "verification_source": "https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieList.do",
        "tracking_only": True,
    },
)


def movie_tracker(game: str, region: str, source: str, *, condition: str,
                  verification_source: str | None = None) -> dict:
    country = {"KR": "한국", "JP": "일본", "US": "미국"}[region]
    item = {
        "game": game, "region": region, "category": "movie",
        "name_ko": f"{country} {game.replace(' 카드', '')} 영화·영상 공개 정보",
        "name_native": f"{game.replace(' 카드', '')} {region} Official Film Watch",
        "start_date": "2026-08-25", "end_date": "2027-12-31",
        "claim_deadline": "2027-12-31", "date_precision": "unannounced",
        "date_label": "개봉·공개일 공식 미발표 · 공식 발표 추적 중",
        "reward": f"{country} 극장 개봉·공식 영상 공개 일정은 실제 발표 후에만 표시",
        "condition": condition, "location": country,
        "status": f"{country} 개봉일 공식 미발표", "source": source,
        "source_grade": "official", "tracking_only": True,
    }
    if verification_source:
        item["verification_source"] = verification_source
    return item


REGIONAL_MOVIE_TRACKERS = KR_MOVIE_TRACKERS + (
    movie_tracker("포켓몬 카드", "JP", "https://www.pokemon.co.jp/info/",
                  condition="포켓몬 일본 공식 발표를 확인하며 새 극장판 개봉일을 임의로 생성하지 않습니다."),
    movie_tracker("나루토 카드", "JP", "https://naruto-official.com/en/news/01_2649",
                  condition="실사 영화의 제작·글로벌 캐스팅만 공식 발표됐으며 일본 개봉일은 발표되지 않았습니다."),
    movie_tracker("원피스 카드", "US", "https://one-piece.com/news/index.html",
                  condition="미국 극장 개봉 또는 현지 배급 일정은 공식 발표가 확인될 때만 표시합니다."),
    movie_tracker("나루토 카드", "US", "https://naruto-official.com/en/news/01_2649",
                  condition="Lionsgate 실사 영화의 제작·글로벌 캐스팅은 공식 발표됐으나 미국 개봉일은 미발표입니다."),
)

# 2026-08-25에 실제 공식 페이지에서 대조한 최소 사실만 유지한다.
# 월/계절/시작일만 발표된 정보에서 내부 검토 범위를 실제 확정일처럼 표시하지 않는다.
OFFICIAL_VERIFIED_SEEDS = (
    {
        "game": "포켓몬 카드", "region": "ASIA", "category": "promo",
        "name_ko": "Pokémon RUN 30 완주자 피카츄 프로모 카드",
        "name_native": "Pokémon RUN Pikachu at Pokémon RUN 30!",
        "start_date": "2026-10-03", "end_date": "2027-01-24", "claim_deadline": "2027-01-24",
        "date_precision": "day",
        "reward": "Pokémon RUN 30 코스를 완주한 검증 참가자에게 Pokémon RUN Pikachu 프로모 카드 1장 지급",
        "condition": "Pokémon RUN 30 등록 참가자가 각 개최지 코스를 완주해야 합니다. 프로모 카드는 양도·현금교환 불가이며 향후 다른 행사에서 배포될 수 있습니다.",
        "location": "필리핀·대만·싱가포르·말레이시아·인도네시아·태국·홍콩",
        "status": "예정",
        "source": "https://tw.portal-pokemon.com/30th/topics/20260902_02/?lang=en",
        "verification_source": "https://pokemongo.com/news/pokemon-run-30-2026",
        "source_grade": "official",
        "event_scope": "official_asia_participation_promo",
        "reward_watch": True,
        "must_show_candidate": True,
        "region_members": ["PH", "TW", "SG", "MY", "ID", "TH", "HK"],
        "excluded_regions": ["KR"],
        "korea_included": False,
    },
    {
        "game": "원피스 카드", "region": "KR", "category": "collaboration",
        "name_ko": "JUMP SHOP in SEOUL 제3탄 · 원피스 포함 공식 팝업",
        "name_native": "期間限定 JUMP SHOP in SEOUL 第3弾",
        "start_date": "2026-09-23", "end_date": "2026-10-06", "claim_deadline": "2026-10-06",
        "date_precision": "day",
        "reward": "ONE PIECE·NARUTO 등 점프 작품의 슈에이샤 공식 라이선스 굿즈 판매. 카드 프로모 증정은 공식 공지에서 별도 확인되지 않음.",
        "condition": "운영시간 10:00~21:00. 상품·재고·입장 방식은 서울미디어코믹스 공식 공지와 현장 안내를 확인하세요.",
        "location": "신세계백화점 강남점 센트럴 1F 오픈 스테이지 · 서울 서초구 신반포로 176",
        "status": "2026-09-23 시작 예정",
        "source": "https://x.com/smg_comic/status/2081560207646441942",
        "verification_source": "https://www.seoulmediacomics.com/",
        "source_grade": "official", "event_scope": "licensed_ip_popup_not_tcg_tournament",
    },
    {
        "game": "나루토 카드", "region": "KR", "category": "collaboration",
        "name_ko": "JUMP SHOP in SEOUL 제3탄 · 나루토 포함 공식 팝업",
        "name_native": "期間限定 JUMP SHOP in SEOUL 第3弾",
        "start_date": "2026-09-23", "end_date": "2026-10-06", "claim_deadline": "2026-10-06",
        "date_precision": "day",
        "reward": "ONE PIECE·NARUTO 등 점프 작품의 슈에이샤 공식 라이선스 굿즈 판매. 카드 프로모 증정은 공식 공지에서 별도 확인되지 않음.",
        "condition": "운영시간 10:00~21:00. 상품·재고·입장 방식은 서울미디어코믹스 공식 공지와 현장 안내를 확인하세요.",
        "location": "신세계백화점 강남점 센트럴 1F 오픈 스테이지 · 서울 서초구 신반포로 176",
        "status": "2026-09-23 시작 예정",
        "source": "https://x.com/smg_comic/status/2081560207646441942",
        "verification_source": "https://www.seoulmediacomics.com/",
        "source_grade": "official", "event_scope": "licensed_ip_popup_not_tcg_tournament",
    },
    {
        "game": "원피스 카드", "region": "KR", "category": "promo",
        "name_ko": "PLAYGO 출시 알림 · 신사황 프로모션 팩 재배포",
        "name_native": "반다이남코코리아 PLAYGO 서비스 출시 알림 프로모션 안내",
        "start_date": "2026-09-01", "end_date": "2027-12-31", "claim_deadline": "2027-12-31",
        "date_precision": "start-only",
        "date_label": "2026년 9월 1일 시작 · PLAYGO 앱 출시 시 종료(종료일 미발표)",
        # ``end_date`` is an internal re-check horizon, not an announced end date.
        # Keep the field name aligned with ``valid()`` so this official seed can
        # repair an older row instead of being rejected by the preflight gate.
        "internal_review_until": "2027-12-31",
        "reward": "출시 알림 신청 후 발급되는 QR을 이벤트 진행 점포에서 제시하면 특별 프로모션 팩 수령. FUN EXPO 2026 수령자는 중복 수령 불가.",
        "condition": "매장별 재고가 다르며 소진 시 종료될 수 있습니다. 공식 공지와 PLAYGO QR 교환 상태를 확인하세요.",
        "location": "한국 PLAYGO 이벤트 진행 점포",
        "status": "2026-09-01 시작 예정 · 앱 출시 시까지",
        "source": "https://onepiece-cardgame.kr/events/view.do?brdno=6517",
        "verification_source": "https://playgo.bandainamcokorea.co.kr/",
        "source_grade": "official",
    },
    {
        "game": "나루토 카드", "region": "JP", "category": "collaboration",
        "name_ko": "NARUTO & BORUTO 닌자마을 한여름 수둔 축제",
        "name_native": "Midsummer Water Style Festival 2026 · Shinobi-Zato",
        "start_date": "2026-07-10", "end_date": "2026-09-30", "claim_deadline": "2026-09-30",
        "reward": "수둔 미션 성공자에게 공식 한정 스티커 4종 중 1종 지급 · 소진 시 종료",
        "condition": "매일 15시 체험. 닌자마을 입장권 별도 필요. 공식 현장 안내를 확인하세요.",
        "location": "일본 아와지시마 NARUTO & BORUTO Shinobi-Zato",
        "status": "진행 중", "source": "https://naruto-official.com/en/news/01_2648",
        "source_grade": "official", "date_precision": "day",
    },
    {
        "game": "원피스 카드", "region": "JP", "category": "collaboration",
        "name_ko": "원피스 밀짚모자 스토어 나고야 공식 개점 행사",
        "name_native": "ONE PIECE 麦わらストア 名古屋店 オープン",
        "start_date": "2026-09-04", "end_date": "2026-09-04", "claim_deadline": "2026-09-04",
        "reward": "나고야점 한정 상품과 공식 오픈 기념 이벤트 정보 확인",
        "condition": "공식 안내 기준 나고야 PARCO 서관 8층에서 2026년 9월 4일 개점합니다.",
        "location": "일본 나고야 PARCO 서관 8층", "status": "예정",
        "source": "https://one-piece.com/news/80639/index.html", "source_grade": "official",
        "date_precision": "day",
    },
    {
        "game": "원피스 카드", "region": "JP", "category": "collaboration",
        "name_ko": "ONE PIECE × NBA HOUSE JAPAN 공식 콜라보 배송",
        "name_native": "LUFFY's NBA HOUSE JAPAN -LOGOTYPE-",
        "start_date": "2026-09-01", "end_date": "2026-09-30", "claim_deadline": "2026-09-30",
        "date_precision": "month", "date_label": "2026년 9월 배송 예정 · 정확한 날짜 미발표",
        "reward": "LUFFY's NBA HOUSE JAPAN 공식 협업 상품 배송 예정월 확인",
        "condition": "공식 발표상 예약은 2026년 5월 31일 종료됐고 배송은 2026년 9월 예정입니다.",
        "location": "일본", "status": "예약 종료 · 2026년 9월 배송 예정",
        "source": "https://one-piece.com/news/79713/index.html", "source_grade": "official",
    },
    {
        "game": "원피스 카드", "region": "JP", "category": "movie",
        "name_ko": "THE ONE PIECE 공식 애니메이션 영상 공개",
        "name_native": "THE ONE PIECE · Netflix 配信予定",
        "start_date": "2027-02-01", "end_date": "2027-02-28", "claim_deadline": "2027-02-28",
        "date_precision": "month", "date_label": "2027년 2월 공개 예정 · 정확한 날짜 미발표",
        "media_type": "streaming_series",
        "reward": "WIT STUDIO 제작 THE ONE PIECE의 공식 Netflix 공개 예정월 확인",
        "condition": "공식 발표는 2027년 2월까지이며 공개일의 일자는 발표되지 않았습니다. 극장 영화로 분류하지 않습니다.",
        "location": "일본 공식 발표 · Netflix", "status": "2027년 2월 공개 예정",
        "source": "https://one-piece.com/news/79329/index.html", "source_grade": "official",
    },
    {
        "game": "포켓몬 카드", "region": "JP", "category": "promo",
        "name_ko": "포켓몬 데크 그대로 배틀 공식 체험 행사",
        "name_native": "デッキそのままバトル、開催！",
        "start_date": "2026-09-02", "end_date": "2027-03-02", "claim_deadline": "2027-03-02",
        "date_precision": "start-only", "date_label": "2026-09-02 시작 · 종료일 공식 미발표",
        "internal_review_until": "2027-03-02",
        "reward": "지정 스타터 덱을 사용하는 공식 체험 배틀 참가 조건 확인",
        "condition": "일본 전국 포켓몬 카드짐·포켓몬센터에서 장기 개최 예정. 종료일은 공식 미발표입니다.",
        "location": "일본 전국 포켓몬 카드짐·포켓몬센터", "status": "2026-09-02 시작 예정",
        "source": "https://www.pokemon-card.com/info/005604.html", "source_grade": "official",
    },
    {
        "game": "나루토 카드", "region": "KR", "category": "promo",
        "name_ko": "한국 나루토 카드게임 행사·정식 출시 공식 발표 추적",
        "name_native": "NARUTO CARD GAME Asia · Global Release Watch",
        "start_date": "2027-06-01", "end_date": "2027-08-31", "claim_deadline": "2027-08-31",
        "date_precision": "season",
        "date_label": "2027년 여름 글로벌 출시 예정 · 한국 행사·발매일 미발표",
        "reward": "한국 출시 여부, 체험회, 프로모 제공 여부를 아시아 공식 공지에서 추적",
        "condition": "글로벌 동시 출시 예정 계절만 발표됐습니다. 한국 개최·한국판 발매·정확한 날짜는 아직 확인되지 않았습니다.",
        "location": "대한민국 공식 일정 확인 중", "status": "한국 행사 공식 미발표",
        "source": "https://www.naruto-cardgame.com/asia-en/", "source_grade": "official",
        "tracking_only": True,
    },
)

# Specific current official notices, independently reviewed on 2026-11-23.
from execution.official_event_watchlist_20261123 import REVIEWED_EVENTS
OFFICIAL_VERIFIED_SEEDS += REVIEWED_EVENTS

# Independently verified physical venues of these specific events. The source
# locale is not a venue; the regional collector already excludes other regions.
# CCXP editions in other countries are not covered by the Brazil 2026 match.
REVIEWED_OUTSIDE_EVENT = re.compile(
    r"\bmanga[\s_-]+barcelona\b|\bccxp[\s_-]*26\b",
    re.I,
)
OUTSIDE_TARGET_REGION = re.compile(
    r"\b(?:utrecht|netherlands|holland|manila|jakarta|hong\s*kong|singapore|"
    r"kuala\s*lumpur|malaysia|indonesia|philippines|paris|france|essen|germany|"
    r"lucca|italy|london|england|canada|toronto|vancouver|guangzhou|china|taiwan)\b|"
    r"위트레흐트|네덜란드|마닐라|자카르타|홍콩|싱가포르|독일|프랑스|이탈리아|광저우|대만",
    re.I,
)
TARGET_REGION_HINTS = {
    "KR": re.compile(r"\b(?:south\s+korea|republic\s+of\s+korea|seoul|busan|seongnam)\b|대한민국|한국|서울|부산|성남", re.I),
    "JP": re.compile(r"\b(?:japan|tokyo|osaka|kyoto|nagoya|yokohama|awaji|shinobi-zato)\b|일본|東京|大阪|名古屋|横浜|淡路", re.I),
    "US": re.compile(r"\b(?:u\.?s\.?a\.?|united\s+states|new\s+york|san\s+francisco|dallas|orlando|anaheim|los\s+angeles)\b|미국|뉴욕|샌프란시스코|댈러스|올랜도", re.I),
    "ASIA": re.compile(r"\b(?:asia|taiwan|taichung|kaohsiung|new\s+taipei|hong\s+kong|singapore|malaysia|kuala\s+lumpur|philippines|manila|thailand|bangkok|indonesia|jakarta)\b|아시아|대만|타이중|가오슝|신베이|홍콩|싱가포르|말레이시아|쿠알라룸푸르|필리핀|마닐라|태국|방콕|인도네시아|자카르타", re.I),
}

TIMEOUT_SECONDS = env_int('TCG_HTTP_TIMEOUT',20,5,60)
MAX_DISCOVERED_PER_INDEX = 2
MAX_DETAIL_REQUESTS_PER_INDEX = 8
MAX_REVIEWED_LINKS_PER_INDEX = 120
EVENT_WORDS = re.compile(
    r"이벤트|행사|축제|페스티벌|페스타|축전|박람회|배틀|교류회|챔피언|토너먼트|프로모|증정|캠페인|팝업|팝업스토어|점프샵|JUMP SHOP|챌린지|도전|개최|특전|배포|콜라보|협업|영화|극장판|개봉|티저|예고편|출시|발매|신탄|부스터|스타터|예약|재발매|재판|재입고|굿즈|공식숍|공식샵|기념|주년|"
    r"러닝|달리기|완주|완주자|참가자|참가보상|참가특전|프로모카드|"
    r"イベント|祭り|祭典|フェス|フェスティバル|バトル|キャンペーン|チャンピオン|チャレンジ|開催|特典|配布|参加|完走|コラボ|映画|劇場版|上映|ティザー|予告編|発売|新弾|ブースター|スターター|予約|再販|再版|再入荷|グッズ|公式ショップ|記念|周年|"
    r"event|festival|card fest|fan fest|battle|championship|tournament|promo|giveaway|league|cup|tutorial|comic con|game night|night|collab|collaboration|convention|expo|challenge|special mission|distribution|movie|film|cinema|screening|teaser|trailer|release|launch|new set|booster|starter|preorder|reprint|re-release|restock|merch|merchandise|official shop|anniversary|commemorative|fun run|pokemon run|pokémon run|runner|participant|completion|finisher|participation reward|promo card",
    re.I,
)

EVENT_CATEGORIES = {
    "promo", "collaboration", "movie", "event", "festival", "tournament",
    "popup", "release", "reprint", "merch", "anniversary",
}


def classify_information_category(text: str) -> str:
    """Map every collected information row into one UI lifecycle category."""
    topic = multi_route_event_discovery._topic(text or "")
    if topic == "collab":
        return "collaboration"
    if topic == "stock":
        return "reprint"
    if topic in EVENT_CATEGORIES:
        return topic
    return "event"


# Existing generated text is not event evidence. Replace only exact fallbacks
# on non-event rows; never rewrite publisher/user-provided titles or terms.
_DISCOVERY_REGIONS = {"JP": "일본", "US": "미국", "ASIA": "아시아", "GLOBAL": "글로벌"}
_DISCOVERY_EVENT_LOCATIONS = {
    "KR": "한국 공식 개최점", "JP": "일본 공식 개최점", "US": "미국 공식 개최점",
    "ASIA": "아시아 공식 개최지", "GLOBAL": "글로벌 공식 행사 · 개최지역 확인 필요",
}
_DISCOVERY_EVENT_REWARD = "공식 행사 안내에서 참가·입상 보상 확인"
_DISCOVERY_EVENT_CONDITION = "공식 안내의 참가 자격·접수 일정·현장 조건을 확인하세요."
_NON_EVENT_COPY = {
    "release": ("출시 소식", "발매·판매 조건은 공식 출처에서 확인하세요."),
    "reprint": ("재판·재출시 소식", "재판매·재입고 범위는 공식 출처에서 확인하세요."),
    "merch": ("상품 소식", "상품 구성·판매 조건은 공식 출처에서 확인하세요."),
    "movie": ("영화·영상 소식", "상영·공개 일정과 대상 지역은 공식 출처에서 확인하세요."),
}


def discovery_display_fields(row: dict) -> dict:
    """Build display-only overrides for exact collector-generated placeholders."""
    category = row.get("category")
    if not isinstance(category, str) or category not in _NON_EVENT_COPY:
        return {}
    topic, condition = _NON_EVENT_COPY[category]
    region = row.get("region")
    region = region if isinstance(region, str) else ""
    label = _DISCOVERY_REGIONS.get(region)
    native = row.get("name_native")
    display = {}
    if label and isinstance(native, str) and native and row.get("name_ko") == f"{label} 공식 행사 · {native}":
        display["name_ko"] = f"{label} 공식 {topic} · {native}"
    if row.get("reward") == _DISCOVERY_EVENT_REWARD:
        display["reward"] = "특전 정보는 공식 출처에서 확인하세요."
    if row.get("condition") == _DISCOVERY_EVENT_CONDITION:
        display["condition"] = condition
    if region in _DISCOVERY_EVENT_LOCATIONS and row.get("location") == _DISCOVERY_EVENT_LOCATIONS[region]:
        display["location"] = "대상 지역은 공식 출처에서 확인하세요."
    return display


def approved_url(url: str, *, allowed_hosts=None) -> str:
    value = validate_public_https_url(url, FETCH_ALLOWED if allowed_hosts is None else allowed_hosts)
    parsed = urllib.parse.urlsplit(value)
    host = (parsed.hostname or "").lower()
    if host in OFFICIAL_SOCIAL_HOSTS:
        parts = [urllib.parse.unquote(part) for part in parsed.path.split("/") if part]
        if len(parts) != 3 or parts[1] != "status" or (parts[0].lower(), parts[2]) not in OFFICIAL_SOCIAL_POSTS:
            raise ValueError("승인되지 않은 공식 SNS 게시물")
    return value


class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        absolute = normalize_public_https_redirect(req.full_url, newurl, FETCH_ALLOWED)
        approved_url(absolute)
        require_public_https(absolute, FETCH_ALLOWED)
        return super().redirect_request(req, fp, code, msg, headers, absolute)


def fetch(url: str) -> str:
    approved_url(url)
    require_public_https(url, FETCH_ALLOWED)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TCG-Grader-Promo-Checker/2.0"})
    opener = urllib.request.build_opener(OfficialRedirect)
    with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        approved_url(response.geturl())
        require_public_https(response.geturl(), FETCH_ALLOWED)
        return response.read(1_500_000).decode("utf-8", "replace")


def plain(value: str) -> str:
    value = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", value))).strip()


class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.parts = []

    def handle_data(self, value):
        if self.href is not None:
            self.parts.append(value)

    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            text = re.sub(r"\s+", " ", " ".join(self.parts)).strip()
            if text:
                self.links.append((self.href, text))
            self.href = None
            self.parts = []


_LOCAL_RANGE_START = re.compile(
    r"(?<!\d)(20\d{2})\s*[./년年-]\s*(\d{1,2})\s*[./월月-]\s*(\d{1,2})"
    r"\s*[일日]?\s*(?:\([^)]*\))?\s*[-–~〜～]\s*"
)
_LOCAL_RANGE_END = re.compile(
    r"(?:(20\d{2})\s*[./년年-]\s*)?(?:(\d{1,2})\s*[./월月-]\s*)?"
    r"(\d{1,2})(?!\d|\s*[일日]?\s*[./:\-~〜～–]\s*\d|\s*[년年월月]|\s*[일日]\s*\d+(?!\d)\s*[일日])\s*[일日]?"
)


def explicit_local_date_range(text: str) -> tuple[str, str] | None:
    """Parse full or abbreviated Korean, Japanese and numeric date ranges."""
    cleaned = plain(text)
    first = _LOCAL_RANGE_START.search(cleaned)
    if first is None:
        return None
    last = _LOCAL_RANGE_END.match(cleaned, first.end())
    if last is None:
        return None
    year, month, start_day = map(int, first.groups())
    end_year, end_month, end_day = last.groups()
    if end_year is not None and end_month is None:
        return None
    final_year = int(end_year) if end_year is not None else year
    final_month = int(end_month) if end_month is not None else month
    if end_year is None and end_month is not None and final_month < month:
        final_year += 1
    try:
        start = dt.date(year, month, start_day)
        end = dt.date(final_year, final_month, int(end_day))
    except ValueError:
        return None
    if end < start:
        return None
    return start.isoformat(), end.isoformat()


def _within_event_window(dates: tuple[str, str]) -> bool:
    start, end = map(dt.date.fromisoformat, dates)
    today = event_today()
    return (today <= end and start <= end and
            start <= today + dt.timedelta(days=550) and (end - start).days <= 370)


def date_range(text: str) -> tuple[str, str] | None:
    explicit = explicit_local_date_range(text)
    if explicit:
        return explicit if _within_event_window(explicit) else None
    if _LOCAL_RANGE_START.search(plain(text)):
        return None
    dates = []
    patterns = (
        r"(20\d{2})[.년/\-]\s*(\d{1,2})[.월/\-]\s*(\d{1,2})",
        r"([A-Za-z]+)\s+(\d{1,2})(?:\s*[-–~]\s*(\d{1,2}))?,?\s+(20\d{2})",
    )
    for year, month, day in re.findall(patterns[0], text):
        try:
            dates.append(dt.date(int(year), int(month), int(day)))
        except ValueError:
            continue
    for month, start, end, year in re.findall(patterns[1], text):
        try:
            first = dt.datetime.strptime(f"{month} {start} {year}", "%B %d %Y").date()
            dates.append(first)
            if end:
                dates.append(first.replace(day=int(end)))
        except ValueError:
            continue
    if not dates:
        month_day = re.findall(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", text)
        if len(month_day) >= 2:
            year = event_today().year
            for month, day in month_day[:2]:
                try:
                    dates.append(dt.date(year, int(month), int(day)))
                except ValueError:
                    continue
    if not dates:
        return None
    start, end = min(dates), max(dates)
    result = start.isoformat(), end.isoformat()
    return result if _within_event_window(result) else None


_KR_ONE_PIECE_MONTH = re.compile(
    r"이벤트\s+기간\s*:?\s*(20[0-9]{2})\s*년\s*(0?[1-9]|1[0-2])\s*월"
    r"\s+(?=이벤트\s+참가\s+방법|참가\s+방법|응모\s+기간)"
)


def _official_kr_one_piece_month(text: str, source: str, region: str, game: str) -> tuple[str, str] | None:
    """Read month precision from the event's own section, never from signup dates."""
    if (region != "KR" or game != "원피스 카드" or not re.fullmatch(
            r"https://(?:www\.)?onepiece-cardgame\.kr/events/view\.do\?brdno=[0-9]{1,8}", source)):
        return None
    matches = _KR_ONE_PIECE_MONTH.findall(plain(text))
    if len(matches) != 1:
        return None
    year, month = map(int, matches[0])
    return (dt.date(year, month, 1).isoformat(),
            dt.date(year, month, calendar.monthrange(year, month)[1]).isoformat())


def detail_date_range(text: str) -> tuple[str, str] | None:
    """Extract an event period from an official detail page without using the news publication date."""
    explicit = explicit_local_date_range(text)
    if explicit:
        return explicit
    cleaned = plain(text)
    if _LOCAL_RANGE_START.search(cleaned):
        return None
    # Generic "Date" labels still occur on official event details, but
    # article metadata is not event evidence. Remove the label only, leaving
    # any following explicit event label available to the parser.
    cleaned = re.sub(
        r"\b(?:Publication|Published|Posting|Posted|Post|(?:Last\s+)?Updated|"
        r"Announcement|Article)\s+Date\b",
        " ", cleaned, flags=re.I,
    )
    english_label = r"\b(?:(?:Event|Distribution)\s+Period|Event\s+Dates?|Period|Date)\b(?:\s*:\s*|\s+)"
    cross_month = re.search(
        english_label +
        r"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?"
        r"([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?"
        r"\s*(?:to|[-–~])\s*(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?"
        r"([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})",
        cleaned, re.I,
    )
    if cross_month:
        first_month, first_day, last_month, last_day, year = cross_month.groups()
        try:
            start = dt.datetime.strptime(f"{first_month} {first_day} {year}", "%B %d %Y").date()
            end = dt.datetime.strptime(f"{last_month} {last_day} {year}", "%B %d %Y").date()
            if end >= start:
                return start.isoformat(), end.isoformat()
        except ValueError:
            pass
    m = re.search(english_label + r"([A-Za-z]+)\s+(\d{1,2})\s*[-–~]\s*(\d{1,2}),?\s+(20\d{2})", cleaned, re.I)
    if m:
        month, start_day, end_day, year = m.groups()
        try:
            start = dt.datetime.strptime(f"{month} {start_day} {year}", "%B %d %Y").date()
            end = dt.datetime.strptime(f"{month} {end_day} {year}", "%B %d %Y").date()
            return start.isoformat(), end.isoformat()
        except ValueError:
            pass
    m = re.search(english_label + r"([A-Za-z]+)\s+(\d{1,2}),?\s+(20\d{2})", cleaned, re.I)
    if m:
        month, day, year = m.groups()
        try:
            value = dt.datetime.strptime(f"{month} {day} {year}", "%B %d %Y").date()
            return value.isoformat(), value.isoformat()
        except ValueError:
            pass
    return None


def _parse_date(value: object) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def normalize_event_dates(item: dict) -> dict:
    repaired = dict(item)
    text = " ".join(str(repaired.get(k, "")) for k in ("name_native", "name_ko"))
    parsed = explicit_local_date_range(text)
    if parsed:
        parsed_start, parsed_end = map(dt.date.fromisoformat, parsed)
        stored_start = _parse_date(repaired.get("start_date"))
        stored_end = _parse_date(repaired.get("end_date"))
        if stored_start is None or stored_start == parsed_start:
            repaired["start_date"] = parsed_start.isoformat()
        if stored_end is None or parsed_end > stored_end:
            repaired["end_date"] = parsed_end.isoformat()
            claim = _parse_date(repaired.get("claim_deadline"))
            if claim is None or claim < parsed_end:
                repaired["claim_deadline"] = parsed_end.isoformat()
    if repaired.get("category") == "movie" and not repaired.get("date_precision"):
        repaired["tracking_only"] = True
        repaired["date_precision"] = "unannounced"
        repaired["date_label"] = "개봉·공개일 공식 미발표 · 공식 발표 추적 중"
    repaired.setdefault("source_grade", "official")
    return repaired


def event_region(default: str, *values: object) -> str | None:
    evidence = " ".join(str(value or "") for value in values)
    if REVIEWED_OUTSIDE_EVENT.search(evidence):
        return None
    if default != "ASIA" and OUTSIDE_TARGET_REGION.search(evidence):
        return None
    found = {region for region, pattern in TARGET_REGION_HINTS.items() if pattern.search(evidence)}
    if len(found) == 1:
        return found.pop()
    if default in found or not found:
        return default
    return None


def _normalized_category(item: dict) -> str:
    category = str(item.get("category", "promo"))
    return "event" if category in {"promo", "collaboration"} else category


def _stable_source(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = urllib.parse.urlsplit(text)
    except ValueError:
        return text
    # Keep query parameters because board-style official sites often use them
    # as the actual article id. Only fragments are presentation state.
    return urllib.parse.urlunsplit((parsed.scheme.lower(), (parsed.netloc or "").lower(),
                                    parsed.path.rstrip("/") or "/", parsed.query, ""))


def event_identity_key(item: dict) -> tuple[str, str, str, str, str]:
    """Stable identity used only for superseding changed versions of one URL.

    It intentionally differs from event_key(): dates are excluded so a schedule
    update on the same official article can replace the old row, but the exact
    source URL and normalized event title remain required so unrelated recurring
    events are not collapsed.
    """
    title = str(item.get("name_native") or item.get("name_ko") or "").lower()
    title = re.sub(
        r"일정\s*(?:변경|연기|취소)\s*(?:안내|공지)?|시간\s*변경|장소\s*변경|"
        r"schedule\s*(?:change|update)|reschedul(?:e|ed|ing)|postpon(?:e|ed|ement)|cancel(?:led|ed|ation)?|"
        r"日程変更|時間変更|会場変更|延期|中止|変更のお知らせ",
        " ", title, flags=re.I,
    )
    normalized = re.sub(r"[^0-9a-z가-힣ぁ-ゟ゠-ヿ一-鿿]+", "", title)
    return (
        str(item.get("game", "")), str(item.get("region", "")),
        _normalized_category(item), _stable_source(item.get("source")), normalized,
    )


def _version_stamp(item: dict) -> dt.datetime:
    best = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    for field in ("discovered_at", "updated_at", "collected_at", "published_at"):
        raw = str(item.get(field) or "").strip()
        if not raw:
            continue
        try:
            stamp = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=dt.timezone.utc)
            stamp = stamp.astimezone(dt.timezone.utc)
            if stamp > best:
                best = stamp
        except ValueError:
            continue
    return best


def _supersede_event(previous: dict, newer: dict) -> dict:
    combined = dict(previous)
    combined.update(newer)
    history = [x for x in (previous.get("change_history") or []) if isinstance(x, dict)][-9:]
    prior_state = {
        "start_date": previous.get("start_date"),
        "end_date": previous.get("end_date"),
        "claim_deadline": previous.get("claim_deadline"),
        "status": previous.get("status"),
        "source": previous.get("source"),
    }
    current_state = {
        "start_date": newer.get("start_date"),
        "end_date": newer.get("end_date"),
        "claim_deadline": newer.get("claim_deadline"),
        "status": newer.get("status"),
        "source": newer.get("source"),
    }
    if prior_state != current_state and prior_state not in history:
        history.append(prior_state)
    if history:
        combined["change_history"] = history[-10:]
        combined["superseded_version_count"] = max(
            int(previous.get("superseded_version_count") or 0) + 1, len(history)
        )
        combined["latest_version_wins"] = True
    for field in ("link_checked_at", "link_status", "link_statuses"):
        if field not in combined and field in previous:
            combined[field] = previous[field]
    return combined


def event_key(item: dict) -> tuple[str, str, str, str, str]:
    title = str(item.get("name_native") or item.get("name_ko") or "").lower()
    aliases = (
        ("limited-battle", r"리미티드\s*배틀|limited\s*battle"),
        ("flagship-battle", r"플래그쉽\s*배틀|flagship\s*battle"),
        ("standard-battle", r"스탠다드\s*배틀|standard\s*battle"),
        ("exchange-meeting", r"교류회"),
        ("new-york-comic-con", r"new\s*york\s*comic\s*con"),
    )
    normalized = next((key for key, pattern in aliases if re.search(pattern, title, re.I)), "")
    if not normalized:
        normalized = re.sub(r"[^0-9a-z가-힣ぁ-ゟ゠-ヿ一-鿿]+", "", title)
    category = _normalized_category(item)
    return (str(item.get("game", "")), str(item.get("region", "")),
            category, str(item.get("start_date", "")), normalized)


def merge_duplicate_events(items: list[dict]) -> tuple[list[dict], int]:
    rows: dict[tuple[str, str, str, str, str], dict] = {}
    identities: dict[tuple[str, str, str, str, str], tuple[str, str, str, str, str]] = {}
    removed = 0
    for item in items:
        key = event_key(item)
        identity = event_identity_key(item)
        previous_key = identities.get(identity) if identity[3] and identity[4] else None
        previous = rows.get(previous_key) if previous_key is not None else rows.get(key)

        if previous is None:
            rows[key] = dict(item)
            if identity[3] and identity[4]:
                identities[identity] = key
            continue

        removed += 1
        same_event_changed_version = previous_key is not None and previous_key != key
        if same_event_changed_version:
            # Discovery rows carry a collection timestamp. If both versions have
            # timestamps, the newer official observation wins. If only the
            # incoming row has one, it is also the newly observed version.
            previous_stamp = _version_stamp(previous)
            incoming_stamp = _version_stamp(item)
            newer = item if incoming_stamp >= previous_stamp else previous
            older = previous if newer is item else item
            combined = _supersede_event(older, newer)
            rows.pop(previous_key, None)
            rows[event_key(combined)] = combined
            identities[identity] = event_key(combined)
            continue

        combined = dict(previous)
        if len(str(item.get("source", ""))) > len(str(previous.get("source", ""))):
            combined["source"] = item["source"]
        for field in ("reward", "condition", "location"):
            if len(str(item.get(field, ""))) > len(str(combined.get(field, ""))):
                combined[field] = item[field]
        if len(str(item.get("name_ko", ""))) < len(str(combined.get("name_ko", ""))):
            combined["name_ko"] = item["name_ko"]
        previous_claim = _parse_date(combined.get("claim_deadline"))
        next_claim = _parse_date(item.get("claim_deadline"))
        if next_claim and (not previous_claim or next_claim > previous_claim):
            combined["claim_deadline"] = next_claim.isoformat()
        rows[key] = combined
        if identity[3] and identity[4]:
            identities[identity] = key
    return list(rows.values()), removed


def coverage_summary(items: list[dict]) -> dict:
    scope = set(EVENT_SCOPE_PAIRS)
    watched = {(game, region) for region, game, _ in INDEXES} & scope
    actual = {(str(item.get("game")), str(item.get("region"))) for item in items} & scope
    movies = ({(str(item.get("game")), str(item.get("region")))
               for item in items if item.get("category") == "movie"} & scope)
    matrix = []
    for game, region in EVENT_SCOPE_PAIRS:
        count = sum(item.get("game") == game and item.get("region") == region for item in items)
        movie_count = sum(item.get("game") == game and item.get("region") == region
                          and item.get("category") == "movie" for item in items)
        matrix.append({"game": game, "region": region, "official_source_count": sum(
            source_game == game and source_region == region
            for source_region, source_game, _ in INDEXES),
            "official_item_count": count, "movie_item_count": movie_count,
            "status": "공식 정보 확인" if count else "공식 발표 확인 중"})
    return {"expected_game_region_pairs": len(EVENT_SCOPE_PAIRS),
            "watched_game_region_pairs": len(watched), "covered_game_region_pairs": len(actual),
            "movie_game_region_pairs": len(movies),
            "missing_source_pairs": [f"{game}:{region}" for game, region in EVENT_SCOPE_PAIRS
                                     if (game, region) not in watched],
            "missing_movie_pairs": [f"{game}:{region}" for game, region in EVENT_SCOPE_PAIRS
                                    if (game, region) not in movies],
            "matrix": matrix}


def social_topic_expected_keys() -> list[str]:
    """Count only the cells the multi-route social collector actually schedules.

    Expanded registry games retain their separately validated official event
    discovery, but they are not part of the core social search loop. Counting
    them here fabricated 2,160 expected cells for 216 actual collector jobs.
    """
    return [
        f"{game}/{region}/{topic}"
        for game in multi_route_event_discovery.GAMES
        for region in multi_route_event_discovery.REGIONS
        for topic in multi_route_event_discovery.COVERAGE_TOPICS
    ]


def effective_expiry(item: dict) -> dt.date | None:
    # Unannounced film/event watches use compatibility dates for storage only.
    # Until an official day is announced, neither date is an actual deadline.
    if item.get("tracking_only") is True and item.get("date_precision") == "unannounced":
        return None
    end = _parse_date(item.get("end_date"))
    claim = _parse_date(item.get("claim_deadline"))
    if end and claim:
        return max(end, claim)
    return claim or end


def is_expired(item: dict, today: dt.date | None = None) -> bool:
    """Return True only after the five full post-event display days.

    Example: an event ending September 5 remains in the current category through
    September 10 and moves to the archive on September 11.
    """
    today = today or event_today()
    expiry = effective_expiry(item)
    return bool(expiry and today > expiry + dt.timedelta(days=ARCHIVE_GRACE_DAYS))


def lifecycle_state(item: dict, today: dt.date | None = None) -> str:
    """Classify an item without dropping verified history."""
    today = today or event_today()
    expiry = effective_expiry(item)
    if expiry is None:
        return "current"
    if today > expiry + dt.timedelta(days=ARCHIVE_GRACE_DAYS):
        return "archive"
    if today > expiry:
        return "recently_ended"
    return "current"


def partition_event_lifecycle(items: list[dict], today: dt.date | None = None) -> tuple[list[dict], list[dict]]:
    """Keep current/recent rows visible and retain older rows in a separate archive."""
    today = today or event_today()
    current, archived = [], []
    for source in items:
        item = dict(source)
        state = lifecycle_state(item, today)
        item["lifecycle"] = state
        expiry = effective_expiry(item)
        if expiry is not None:
            item["archive_on"] = (expiry + dt.timedelta(days=ARCHIVE_GRACE_DAYS + 1)).isoformat()
        else:
            # Do not carry forward an archive date derived from an unannounced
            # movie placeholder after the record returns to official tracking.
            item.pop("archive_on", None)
        (archived if state == "archive" else current).append(item)
    return current, archived


def purge_expired(items: list[dict], today: dt.date | None = None) -> tuple[list[dict], list[dict]]:
    """Backward-compatible name: the second list is archived, never deleted."""
    return partition_event_lifecycle(items, today)


def valid(item: dict, *, scope=None) -> bool:
    required = ("game", "region", "name_ko", "start_date", "end_date", "reward", "condition", "source")
    if not isinstance(item, dict) or not all(item.get(key) for key in required):
        return False
    games, regions, hosts = (GAMES, EVENT_REGIONS, None) if scope is None else scope
    if item.get("region") not in regions or item.get("game") not in games:
        return False
    if item.get("category", "promo") not in EVENT_CATEGORIES:
        return False
    if item.get("source_grade", "official") != "official":
        return False
    try:
        approved_url(item["source"], allowed_hosts=hosts)
        if item.get("verification_source"):
            approved_url(item["verification_source"], allowed_hosts=hosts)
        start = dt.date.fromisoformat(item["start_date"])
        end = dt.date.fromisoformat(item["end_date"])
        claim = _parse_date(item.get("claim_deadline"))
        if item.get("claim_deadline") and claim is None:
            return False
        precision = item.get("date_precision", "day")
        if precision not in DATE_PRECISIONS:
            return False
        if precision != "day" and not item.get("date_label"):
            return False
        if precision == "month" and (start.day != 1 or start.year != end.year
                                      or start.month != end.month
                                      or (end + dt.timedelta(days=1)).month == end.month):
            return False
        if precision == "start-only" and item.get("internal_review_until") != item.get("end_date"):
            return False
        if precision == "unannounced" and item.get("tracking_only") is not True:
            return False
    except (ValueError, TypeError):
        return False
    return start <= end and (claim is None or claim >= start)


def _resolved_discovery_results(indexes, futures) -> list[tuple[list[dict], list[str]]]:
    """Keep a single crashing official source from discarding other discoveries.

    Fail closed: all worker exceptions and malformed responses become explicit
    collection errors. The outer verification/publishing gates still decide
    whether any refreshed output is eligible for release.
    """
    if len(indexes) != len(futures):
        raise ValueError("공식 탐색 작업 개수 불일치")
    resolved = []
    for (region, game, _root_url), future in zip(indexes, futures):
        try:
            payload = future.result()
            if not isinstance(payload, tuple) or len(payload) != 2:
                raise ValueError("공식 탐색 결과 형식 오류")
            discovered, errors = payload
            if (
                not isinstance(discovered, list)
                or not isinstance(errors, list)
                or any(not isinstance(item, dict) for item in discovered)
                or any(not isinstance(error, str) for error in errors)
            ):
                raise ValueError("공식 탐색 결과 자료형 오류")
        except Exception as exc:
            resolved.append(([], [f"{region} {game} 탐색 작업 예외: {diagnostic_exception(exc)}"]))
        else:
            resolved.append((discovered, errors))
    return resolved


def _discovery_link(root_url, region, href, label):
    """Apply the existing source and title-region gates before detail I/O."""
    if not EVENT_WORDS.search(label) or len(label) < 8:
        return None
    target = urllib.parse.urljoin(root_url, href).split("#", 1)[0]
    try:
        approved_url(target)
    except ValueError:
        return None
    native = re.sub(r"\s+", " ", label).strip()[:140]
    actual_region = event_region(region, native, target)
    if actual_region is None:
        return None
    return target, native, actual_region


def discover(index: tuple[str, str, str]) -> tuple[list[dict], list[str]]:
    region, game, root_url = index
    rows = []
    errors = []
    try:
        raw = fetch(root_url)
        parser = AnchorParser()
        parser.feed(raw)
        # A fixed two-result budget otherwise rediscovers the same old links on
        # every run and starves unseen notices below them. Existing rows are
        # rechecked separately; spend discovery capacity on unseen URLs first.
        try:
            saved = json.loads(safe_read_text(DATA))
            if not isinstance(saved, dict):
                saved = {}
            known = {row.get("source") for key in ("items", "archive_items")
                     for row in saved.get(key, []) if isinstance(row, dict)}
        except (OSError, ValueError, TypeError):
            known = set()
        links = sorted(parser.links, key=lambda entry:
                       urllib.parse.urljoin(root_url, entry[0]).split("#", 1)[0] in known)
        seen=set();detail_requests=0
        detail_budget_reported = False
        for number,(href, label) in enumerate(links):
            if number>=MAX_REVIEWED_LINKS_PER_INDEX:
                errors.append(f'{region} {game} 신규행사 탐색: link review budget reached');break
            if len(rows) >= MAX_DISCOVERED_PER_INDEX:
                if any(candidate[0] not in known | seen
                       for h, text in links[number:]
                       if (candidate := _discovery_link(root_url, region, h, text)) is not None):
                    errors.append(f'{region} {game} 신규행사 탐색: result budget reached · 추가 공지 미확인')
                break
            candidate = _discovery_link(root_url, region, href, label)
            if candidate is None:
                continue
            target, native, actual_region = candidate
            if target in seen:
                continue
            seen.add(target)
            dates = date_range(label)
            detail_text = ""
            month_precision = False
            if dates is None:
                if detail_requests>=MAX_DETAIL_REQUESTS_PER_INDEX:
                    if not detail_budget_reported:
                        errors.append(f'{region} {game} 신규행사 탐색: detail request budget reached')
                        detail_budget_reported = True
                    # Keep the strictly bounded index scan: later notices may
                    # already carry sufficient date evidence without a fetch.
                    continue
                detail_requests+=1
                # Correlate one public notice without exposing its URL or query.
                notice_key = hashlib.sha256(target.encode("utf-8")).hexdigest()[:16]
                detail_context = f"{region} {game} 상세 확인"
                try:
                    detail_text = fetch(target)
                    official_month = _official_kr_one_piece_month(detail_text, target, region, game)
                    month_precision = official_month is not None
                    dates = official_month if month_precision else detail_date_range(detail_text)
                except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
                    errors.append(f"{detail_context}: {diagnostic_exception(exc)} [notice={notice_key}]")
                    continue
                if dates is None or not _within_event_window(dates):
                    reason = "date_not_found" if dates is None else "date_out_of_window"
                    errors.append(f"{detail_context}: event date evidence missing [{reason}; notice={notice_key}]")
                    continue
            start, end = dates
            row = {
                "game": game,
                "region": actual_region,
                "category": classify_information_category(native),
                "name_ko": native if actual_region == "KR" else f"{_DISCOVERY_REGIONS[actual_region]} 공식 행사 · {native}",
                "name_native": native,
                "start_date": start,
                "end_date": end,
                "claim_deadline": end,
                "reward": _DISCOVERY_EVENT_REWARD,
                "condition": _DISCOVERY_EVENT_CONDITION,
                "location": _DISCOVERY_EVENT_LOCATIONS[actual_region],
                "status": "진행 중" if dt.date.fromisoformat(start) <= event_today() else "예정",
                "source": target,
                "source_grade": "official",
                "discovered_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            }
            if month_precision:
                year, month = map(int, start[:7].split("-"))
                row.update(date_precision="month", claim_deadline=None,
                           date_evidence_kind="kr_one_piece_official_event_month",
                           date_label=f"{year}년 {month}월 · 정확한 일자 미발표",
                           status="월 일정 공지 · 정확한 일자 미발표")
            row.update(discovery_display_fields(row))
            rows.append(row)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
        errors.append(f"{region} {game} 신규행사 탐색: {diagnostic_exception(exc)}")
    return rows, errors


def _secondary_verification_transient(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return int(exc.code) in {401, 403, 405, 406, 409, 429, 500, 502, 503, 504}
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(token in text for token in (
        "timeout", "timed out", "urlerror", "temporary", "connection",
        "name resolution", "remote end closed", "reset by peer",
    ))


def _pokemon_kr_same_company_event_index(url: str) -> str | None:
    """Return the same-company event index for dynamic Korean Pokémon detail pages."""
    try:
        parsed = urllib.parse.urlsplit(str(url or ""))
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host not in {"pokemoncard.co.kr", "www.pokemoncard.co.kr", "new.pokemonkorea.co.kr"}:
        return None
    if not re.fullmatch(r"/card/\d+/?", parsed.path or ""):
        return None
    return POKEMON_KR_NEWS


def check_existing(item: dict) -> tuple[dict, str | None]:
    checked = dict(item)
    try:
        collection_url = str(checked.get("collection_source") or checked["source"])
        try:
            page = fetch(collection_url)
        except urllib.error.HTTPError as exc:
            parsed = urllib.parse.urlsplit(collection_url)
            host = (parsed.hostname or "").lower()
            if int(getattr(exc, "code", 0) or 0) not in {404, 410} or host not in {
                "pokemoncard.co.kr", "www.pokemoncard.co.kr", "new.pokemonkorea.co.kr"
            }:
                raise
            page = fetch(POKEMON_KR_NEWS)
            checked["collection_fallback_source"] = POKEMON_KR_NEWS
            checked["collection_fallback_checked_at"] = dt.datetime.now(
                dt.timezone.utc
            ).isoformat(timespec="seconds")
            collection_url = POKEMON_KR_NEWS
        if checked.get("date_evidence_kind") == "kr_one_piece_official_event_month":
            evidence = _official_kr_one_piece_month(
                page, collection_url, checked.get("region"), checked.get("game"))
            if (collection_url != checked.get("source") or evidence is None
                    or evidence != (checked.get("start_date"), checked.get("end_date"))):
                raise ValueError("공식 행사 월 일정 근거 변경 또는 누락")
        required = checked.get("required_evidence")
        if required:
            if not isinstance(required, list) or len(required) > 12 or not all(
                isinstance(term, str) and 0 < len(term) <= 150 for term in required
            ):
                raise ValueError("공식 상세 근거 조건 형식 오류")
            body = plain(page).casefold()
            if not all(term.casefold() in body for term in required):
                raise ValueError("공식 상세 일정·행사 근거 확인 실패")
            if collection_url == checked.get("source"):
                checked["link_status"] = "정상"
                checked["link_checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                checked["content_checked_at"] = checked["link_checked_at"]
        if checked.get("tracking_only"):
            secondary = str(checked.get("verification_source") or "").strip()
            if secondary and secondary != checked.get("source"):
                checked["verification_checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                try:
                    fetch(secondary)
                except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
                    if not _secondary_verification_transient(exc):
                        return checked, f"{checked['name_ko']} 보조검증: {diagnostic_exception(exc)}"
                    checked["verification_status"] = "secondary_temporarily_unavailable"
                    checked["verification_error"] = diagnostic_exception(exc)
                else:
                    checked["verification_status"] = "secondary_reachable"
                    checked.pop("verification_error", None)
            return checked, None

        native_tokens = re.findall(r"[가-힣ァ-ヶ一-龠]{4,}|[A-Za-z]{5,}", checked.get("name_native", ""))[:4]
        korean_tokens = re.findall(r"[가-힣]{4,}", checked.get("name_ko", ""))[:3]
        if native_tokens or korean_tokens:
            lowered = page.lower()
            tokens = native_tokens + korean_tokens
            if not any(token.lower() in lowered for token in tokens):
                fallback_url = _pokemon_kr_same_company_event_index(collection_url)
                if fallback_url:
                    fallback_page = fetch(fallback_url)
                    fallback_lowered = fallback_page.lower()
                    if any(token.lower() in fallback_lowered for token in tokens):
                        checked["collection_fallback_source"] = fallback_url
                        checked["collection_fallback_checked_at"] = dt.datetime.now(
                            dt.timezone.utc
                        ).isoformat(timespec="seconds")
                        return checked, None
                raise ValueError("행사명 확인 실패")
        return checked, None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
        return checked, f"{checked['name_ko']}: {diagnostic_exception(exc)}"


def refresh_auxiliary_coverage_metadata(data: dict | None = None, *, write: bool = False) -> dict:
    """Synchronize candidate metadata after the integrated pipeline, without network I/O."""
    if data is None:
        data = json.loads(safe_read_text(DATA))
    if not isinstance(data, dict):
        raise ValueError("행사 메타데이터 형식 오류")
    errors: list[str] = []
    try:
        supplementary_path = ROOT / "supplementary_candidates.json"
        supplementary = json.loads(safe_read_text(supplementary_path)) if supplementary_path.exists() else {}
        data["supplementary_candidate_count"] = len(supplementary.get("items", [])) if isinstance(supplementary, dict) else 0
        data["supplementary_collection_mode"] = "post-integration-synchronized"
    except Exception as exc:
        data["supplementary_candidate_count"] = 0
        data["supplementary_collection_mode"] = "deferred-read-error"
        errors.append(f"보조후보 DB 읽기: {diagnostic_exception(exc)}")

    expected_keys = social_topic_expected_keys()
    try:
        social_path = ROOT / "social_event_candidates.json"
        social = json.loads(safe_read_text(social_path)) if social_path.exists() else {}
        if not isinstance(social, dict):
            raise ValueError("SNS/Google 후보 최상위 형식 오류")
        data["social_candidate_count"] = len(social.get("items", []))
        data["official_social_candidate_count"] = int(social.get("official_social_candidate_count") or 0)
        data["social_cross_checked_count"] = int(social.get("cross_checked_count") or 0)
        coverage = social.get("topic_coverage") if isinstance(social.get("topic_coverage"), dict) else {}
        data["social_topic_coverage"] = coverage
        data["social_topic_expected_cells"] = len(expected_keys)
        data["social_topic_covered_cells"] = sum(1 for key in expected_keys if int(coverage.get(key) or 0) > 0)
        undiscovered = [key for key in expected_keys if int(coverage.get(key) or 0) == 0]
        data["social_topic_missing_cells"] = undiscovered
        data["social_topic_undiscovered_cells"] = undiscovered
        data["social_topic_attempted_cells"] = int(social.get("topic_query_attempted_cells") or 0)
        data["social_topic_successful_cells"] = int(social.get("topic_query_successful_cells") or 0)
        failed_cells = social.get("topic_query_failed_cells")
        data["social_topic_failed_cells"] = [str(x) for x in failed_cells if str(x).strip()] if isinstance(failed_cells, list) else []
        data["social_topic_collection_complete"] = bool(len(expected_keys) and data["social_topic_attempted_cells"] >= len(expected_keys))
        data["social_topic_source_updated_at"] = social.get("updated_at")
        data["social_collection_mode"] = "post-integration-synchronized"
    except Exception as exc:
        data["social_candidate_count"] = 0
        data["official_social_candidate_count"] = 0
        data["social_cross_checked_count"] = 0
        data["social_topic_coverage"] = {}
        data["social_topic_expected_cells"] = len(expected_keys)
        data["social_topic_covered_cells"] = 0
        data["social_topic_missing_cells"] = expected_keys
        data["social_topic_undiscovered_cells"] = expected_keys
        data["social_topic_attempted_cells"] = 0
        data["social_topic_successful_cells"] = 0
        data["social_topic_failed_cells"] = []
        data["social_topic_collection_complete"] = False
        data["social_collection_mode"] = "deferred-read-error"
        errors.append(f"SNS/Google 후보 DB 읽기: {diagnostic_exception(exc)}")
    data["auxiliary_coverage_synced_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    data["auxiliary_coverage_errors"] = errors[:20]
    if errors:
        current_errors = [str(x) for x in (data.get("collection_errors") or []) if str(x).strip()]
        data["collection_errors"] = list(dict.fromkeys(current_errors + errors))[:80]
    # Apply again after integration/last-good fallback. A successful link check
    # or restored snapshot cannot resurrect a notice beyond the user-approved
    # retention horizon. Only event-news lists are affected.
    from execution.event_retention_20261123 import apply_retention
    data = apply_retention(data, today=event_today())
    # A restored last-good snapshot may cross the five-day archive boundary
    # without reaching the fourteen-day deletion boundary. Reuse the exact
    # collector lifecycle policy and the same KST day used by retention.
    today = dt.date.fromisoformat(data["retention_checked_on"])
    data["items"], data["archive_items"] = partition_event_lifecycle(
        [*data["items"], *data.get("archive_items", [])], today=today)
    data["archive_event_count"] = data["expired_event_count"] = len(data["archive_items"])
    data["expired_event_names"] = [row["name_ko"] for row in data["archive_items"]][:50]
    retained = data["items"]
    data["coverage"] = coverage_summary(retained)
    data["kr_movie_tracking_count"] = sum(row.get("region") == "KR" and row.get("category") == "movie" for row in retained)
    if isinstance(data.get("collection_status"), str):
        movie_pairs = data["coverage"]["movie_game_region_pairs"]
        data["collection_status"] = re.sub(r"영화정보 \d+/9 조합 추적", f"영화정보 {movie_pairs}/9 조합 추적", data["collection_status"])
    if write:
        atomic_write_json(DATA, data, suffix=".aux-sync.tmp")
    return data


def main() -> dict:
    data = json.loads(safe_read_text(DATA))
    original = data.get("items", [])
    original_archive = data.get("archive_items", [])
    if not isinstance(original, list) or not isinstance(original_archive, list):
        raise ValueError("행사 목록 형식 오류")
    errors = []
    valid_original = []
    repaired_count = 0
    outside_region_names = []
    for item in [*original, *original_archive]:
        if not isinstance(item, dict):
            errors.append("구조 오류: 잘못된 행사 항목")
            continue
        repaired = normalize_event_dates(item)
        old_source = str(repaired.get("source") or "")
        migrated_source = canonical_pokemon_kr_card_url(old_source)
        if migrated_source != old_source:
            repaired["source"] = migrated_source
            old_source = migrated_source
            repaired_count += 1
        old_collection_source = str(repaired.get("collection_source") or "")
        migrated_collection_source = canonical_pokemon_kr_card_url(old_collection_source)
        if migrated_collection_source != old_collection_source:
            repaired["collection_source"] = migrated_collection_source
            repaired_count += 1
        replacement_source = OFFICIAL_SOURCE_REPLACEMENTS.get(old_source)
        if replacement_source:
            repaired["source"] = replacement_source
            repaired_count += 1
        if (
            repaired.get("game") == "포켓몬 카드"
            and repaired.get("region") == "KR"
            and str(repaired.get("source") or "").startswith("https://pokemonkorea.co.kr/")
        ):
            source_value = str(repaired.get("source") or "")
            if re.fullmatch(r"https://pokemonkorea\.co\.kr/news/2/\d{1,8}/?", source_value):
                repaired.setdefault("collection_source", source_value)
            else:
                repaired.setdefault("collection_source", POKEMON_KR_NEWS)
        actual_region = event_region(str(repaired.get("region", "")), repaired.get("name_native"),
                                     repaired.get("name_ko"), repaired.get("source"), repaired.get("location"))
        if actual_region is None:
            outside_region_names.append(str(repaired.get("name_ko", "이름 없음")))
            continue
        if actual_region != repaired.get("region"):
            repaired["region"] = actual_region
            repaired_count += 1
        if repaired.get("end_date") != item.get("end_date") or repaired.get("claim_deadline") != item.get("claim_deadline"):
            repaired_count += 1
        if valid(repaired):
            valid_original.append(repaired)
        else:
            errors.append(f"구조 오류: {item.get('name_ko', '이름 없음')}")

    movie_tracker_key = {(x.get("game"), x.get("region"), x.get("category"), x.get("name_ko")) for x in valid_original}
    for tracker in REGIONAL_MOVIE_TRACKERS:
        key = (tracker["game"], tracker["region"], tracker["category"], tracker["name_ko"])
        found = next((i for i,x in enumerate(valid_original)
                      if (x.get("game"),x.get("region"),x.get("category"),x.get("name_ko")) == key), None)
        if found is None:
            valid_original.append(normalize_event_dates(dict(tracker)))
            movie_tracker_key.add(key)
        else:
            previous=valid_original[found]
            refreshed={**previous,**tracker}
            for field in ("link_checked_at","link_status","link_statuses"):
                if field in previous:
                    refreshed[field]=previous[field]
            valid_original[found]=normalize_event_dates(refreshed)

    seeded_count = 0
    for seed in OFFICIAL_VERIFIED_SEEDS:
        found = next((index for index, current in enumerate(valid_original)
                      if current.get("game") == seed["game"]
                      and current.get("region") == seed["region"]
                      and current.get("category") == seed["category"]
                      and current.get("source") == seed["source"]), None)
        if found is None:
            valid_original.append(dict(seed))
            seeded_count += 1
        else:
            valid_original[found] = {**valid_original[found], **seed}

    for item in valid_original:
        if item.get("region") == "US" and item.get("game") == "포켓몬 카드" \
                and "world" in str(item.get("name_native", "")).lower():
            item["verification_source"] = "https://www.pokemon-card.com/info/005605.html"

    valid_original, merged_existing = merge_duplicate_events(valid_original)
    existing, archived = partition_event_lifecycle(valid_original)
    archived_names = [item.get("name_ko", "이름 없음") for item in archived]
    if (original or original_archive) and not existing and not archived:
        raise ValueError("기존 행사 대량 삭제 방지")

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        checked_futures = [pool.submit(check_existing, item) for item in existing]
        discovery_futures = [pool.submit(discover, idx) for idx in INDEXES]
        checked_results = [future.result() for future in checked_futures]
        discovery_results = _resolved_discovery_results(INDEXES, discovery_futures)

    # Cinema schedules live outside card-game sites. Keep failure isolated and
    # explicit; an unreachable feed must not erase existing events or fake a
    # successful date/content refresh.
    from execution.official_cinema_news_20261123 import collect as collect_cinema
    try:
        cinema_rows, cinema_errors = collect_cinema(fetch)
        discovery_results.append((cinema_rows, cinema_errors))
    except (OSError, ValueError, TypeError, UnicodeError) as exc:
        discovery_results.append(([], ["공식 극장 뉴스 수집: " + diagnostic_exception(exc)]))

    checked = []
    known_keys = set()
    known_identities = set()
    secondary_verification_warnings = []
    for item, error in checked_results:
        checked.append(item)
        known_keys.add(event_key(item))
        known_identities.add(event_identity_key(item))
        if item.get("verification_status") == "secondary_temporarily_unavailable":
            secondary_verification_warnings.append(
                f"{item.get('name_ko', '이름 없음')}: {item.get('verification_error', '보조검증 일시 확인불가')}"
            )
        if error:
            errors.append(error)

    added = 0
    updated = 0
    for discovered, discovery_errors in discovery_results:
        errors.extend(discovery_errors)
        for item in discovered:
            key = event_key(item)
            identity = event_identity_key(item)
            if key not in known_keys and valid(item):
                checked.append(item)
                known_keys.add(key)
                if identity in known_identities:
                    updated += 1
                else:
                    added += 1
                known_identities.add(identity)

    checked, merged_discovered = merge_duplicate_events(checked)

    # Rejoin the untouched archive before the final partition so a newly found
    # schedule for the same official event can supersede its archived version.
    all_verified, merged_archive = merge_duplicate_events([*checked, *archived])
    checked, archived = partition_event_lifecycle(all_verified)
    archived_names = [item.get("name_ko", "이름 없음") for item in archived]
    data["items"] = checked
    data["archive_items"] = archived
    data["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    data["new_event_count"] = added
    data["updated_event_count"] = updated
    data["event_supersession_policy"] = "same game/region/category + exact official source URL + stable event title: newest observed schedule/status replaces stale duplicate while change_history is retained"
    data["official_seed_refresh_count"] = seeded_count
    data["merged_duplicate_event_count"] = merged_existing + merged_discovered + merged_archive
    data["excluded_outside_region_count"] = len(outside_region_names)
    data["excluded_outside_region_names"] = outside_region_names[:30]
    data["expired_event_count"] = len(archived)
    data["repaired_date_count"] = repaired_count
    data["expired_event_names"] = archived_names[:50]
    data["archive_event_count"] = len(archived)
    data["archive_grace_days"] = ARCHIVE_GRACE_DAYS
    data["last_expiry_cleanup_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    data["expiry_policy"] = "end_date/claim_deadline 중 더 늦은 종료일까지 표시하고 종료 후 5일차까지 현재 목록 유지, 6일째부터 보관함으로 이동, 종료·수령마감 후 14일에 자동 삭제. 종료일 없는 추적은 별도 14일 보존 규칙 적용"
    data["discovery_sources"] = len(INDEXES) + 3
    data["cinema_discovery_sources"] = 3
    data["coverage"] = coverage_summary(checked)
    data["official_source_policy"] = "공식 HTTPS 허용목록 + 정확히 승인된 공식 SNS 게시물 + 실제 개최지 판별 + 월/계절/미발표 날짜 정확도 보존 + 일반 SNS/Google 후보는 공식 검증 전 자동승격 금지"
    today_iso = event_today().isoformat()
    data["official_reference_check_attempted_on"] = today_iso
    if not errors:
        data["official_reference_checked_on"] = today_iso
    kr_movie_count = sum(1 for x in checked if x.get("region") == "KR" and x.get("category") == "movie")
    data["kr_movie_tracking_count"] = kr_movie_count
    movie_pairs = data["coverage"]["movie_game_region_pairs"]
    data["secondary_verification_warnings"] = secondary_verification_warnings[:50]
    data["collection_status"] = (
        f"정상 · 보조검증 {len(secondary_verification_warnings)}건 재확인 대기 · 한·일·미 영화정보 {movie_pairs}/9 조합 추적"
        if not errors and secondary_verification_warnings
        else (
            f"정상 · 한·일·미 영화정보 {movie_pairs}/9 조합 추적" if not errors
            else f"기존 확인자료 유지 · 일부 출처 재확인 필요 · 한·일·미 영화정보 {movie_pairs}/9 조합 추적"
        )
    )
    data["collection_errors"] = errors
    data = refresh_auxiliary_coverage_metadata(data, write=False)
    atomic_write_json(DATA,data,suffix=".json.tmp")
    return data


if __name__ == "__main__":
    main()
