from datetime import date, datetime
import json
import re
import sqlite3
import ssl
import time
import urllib.parse
import urllib.request
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Astrology 운세 아카이브", page_icon="🔮", layout="wide"
)

DB_PATH = "horoscope_archive.db"
SSL_CONTEXT = ssl._create_unverified_context()

BASE_DOMAIN = "https://www.asahi.co.jp"
WEEK_URL = BASE_DOMAIN + "/ohaasa/week/horoscope/"
HOROSCOPE_JSON_URL = BASE_DOMAIN + "/data/ohaasa2020/horoscope.json"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": WEEK_URL,
    "Accept": "application/json, text/html, */*;q=0.8",
    "Accept-Language": "ja,ko-KR;q=0.9,ko;q=0.8",
}

ZODIAC_INFO = {
    "양자리": {
        "eng": "aries",
        "code": "01",
        "symbol": "♈",
        "dates": "3/21~4/19",
    },
    "황소자리": {
        "eng": "taurus",
        "code": "02",
        "symbol": "♉",
        "dates": "4/20~5/20",
    },
    "쌍둥이자리": {
        "eng": "gemini",
        "code": "03",
        "symbol": "♊",
        "dates": "5/21~6/21",
    },
    "게자리": {
        "eng": "cancer",
        "code": "04",
        "symbol": "♋",
        "dates": "6/22~7/22",
    },
    "사자자리": {
        "eng": "leo",
        "code": "05",
        "symbol": "♌",
        "dates": "7/23~8/22",
    },
    "처녀자리": {
        "eng": "virgo",
        "code": "06",
        "symbol": "♍",
        "dates": "8/23~9/22",
    },
    "천칭자리": {
        "eng": "libra",
        "code": "07",
        "symbol": "♎",
        "dates": "9/23~10/22",
    },
    "전갈자리": {
        "eng": "scorpio",
        "code": "08",
        "symbol": "♏",
        "dates": "10/23~11/22",
    },
    "사수자리": {
        "eng": "sagittarius",
        "code": "09",
        "symbol": "♐",
        "dates": "11/23~12/24",
    },
    "염소자리": {
        "eng": "capricorn",
        "code": "10",
        "symbol": "♑",
        "dates": "12/25~1/19",
    },
    "물병자리": {
        "eng": "aquarius",
        "code": "11",
        "symbol": "♒",
        "dates": "1/20~2/18",
    },
    "물고기자리": {
        "eng": "pisces",
        "code": "12",
        "symbol": "♓",
        "dates": "2/19~3/20",
    },
}

CODE_TO_KOR = {v["code"]: k for k, v in ZODIAC_INFO.items()}

# 단일 행운 아이템 전용 사전 (전체 일치 시에만 사용)
ITEM_DICTIONARY = {
    "のどあめ": "목캔디",
    "ペンケース": "필통",
    "水色": "하늘색",
    "紺色": "남색",
    "茶色": "갈색",
    "白色": "흰색",
    "黒色": "검은색",
    "赤色": "빨간색",
    "青色": "파란색",
    "黄色": "노란색",
    "緑色": "초록색",
}


def get_zodiac_from_birthday(bday: date) -> str:
  m, d = bday.month, bday.day
  if (m == 3 and d >= 21) or (m == 4 and d <= 19):
    return "양자리"
  elif (m == 4 and d >= 20) or (m == 5 and d <= 20):
    return "황소자리"
  elif (m == 5 and d >= 21) or (m == 6 and d <= 21):
    return "쌍둥이자리"
  elif (m == 6 and d >= 22) or (m == 7 and d <= 22):
    return "게자리"
  elif (m == 7 and d >= 23) or (m == 8 and d <= 22):
    return "사자자리"
  elif (m == 8 and d >= 23) or (m == 9 and d <= 22):
    return "처녀자리"
  elif (m == 9 and d >= 23) or (m == 10 and d <= 22):
    return "천칭자리"
  elif (m == 10 and d >= 23) or (m == 11 and d <= 22):
    return "전갈자리"
  elif (m == 11 and d >= 23) or (m == 12 and d <= 24):
    return "사수자리"
  elif (m == 12 and d >= 25) or (m == 1 and d <= 19):
    return "염소자리"
  elif (m == 1 and d >= 20) or (m == 2 and d <= 18):
    return "물병자리"
  else:
    return "물고기자리"


def init_db():
  conn = sqlite3.connect(DB_PATH)
  c = conn.cursor()
  c.execute("""
        CREATE TABLE IF NOT EXISTS ohaasa_history (
            date TEXT,
            sign TEXT,
            rank INTEGER,
            description TEXT,
            lucky_item TEXT,
            PRIMARY KEY (date, sign)
        )
    """)
  conn.commit()
  conn.close()


def save_ohaasa_records(target_date: str, records: list):
  conn = sqlite3.connect(DB_PATH)
  c = conn.cursor()
  for r in records:
    c.execute(
        """
            INSERT OR REPLACE INTO ohaasa_history
            (date, sign, rank, description, lucky_item)
            VALUES (?, ?, ?, ?, ?)
        """,
        (
            target_date,
            r["sign"],
            r["rank"],
            r["description"],
            r["lucky_item"],
        ),
    )
  conn.commit()
  conn.close()


def load_ohaasa_by_date(target_date: str) -> pd.DataFrame:
  conn = sqlite3.connect(DB_PATH)
  query = """
        SELECT * FROM ohaasa_history
        WHERE date = ?
        ORDER BY rank ASC
    """
  df = pd.read_sql_query(query, conn, params=(target_date,))
  conn.close()
  return df


def load_sign_history(sign: str) -> pd.DataFrame:
  conn = sqlite3.connect(DB_PATH)
  query = """
        SELECT
            date AS 날짜,
            rank AS 순위,
            lucky_item AS 물건,
            description AS 운세설명
        FROM ohaasa_history
        WHERE sign = ?
        ORDER BY date DESC
    """
  df = pd.read_sql_query(query, conn, params=(sign,))
  conn.close()
  return df


def contains_japanese(text: str) -> bool:
  """번역 후에도 히라가나/가타카나가 남아있는지 확인합니다."""
  return bool(re.search(r"[\u3040-\u309F\u30A0-\u30FF]", text))


def clean_korean_tone(text: str) -> str:
  """번역 완료된 한국어 문장의 어미를 자연스럽게 보정합니다."""
  replacements = [
      ("해 네", "하세요"),
      ("줘 네", "주세요"),
      ("봐 네", "보세요"),
      ("지 마", "지 마세요"),
      ("할지도", "할 수 있어요"),
      ("인 예감", "이 들 것 같아요"),
      ("하는 것이 좋을지도", "하는 것을 추천해요"),
      ("하지 않도록", "하지 않도록 주의하세요"),
      ("마주해", "마주하세요"),
      ("움직이자", "움직여 보세요"),
      ("정리해 네", "정리해 보세요"),
      ("사과해 네", "사과하세요"),
      ("어프로치해 네", "다가가 보세요"),
      ("발휘해 네", "발휘해 보세요"),
  ]
  for old, new in replacements:
    text = text.replace(old, new)
  return re.sub(r"\s+", " ", text).strip()


def translate_with_google(text: str) -> str:
  encoded = urllib.parse.quote(text)
  url = (
      "https://translate.googleapis.com/translate_a/single"
      f"?client=gtx&sl=ja&tl=ko&dt=t&q={encoded}"
  )
  req = urllib.request.Request(
      url, headers={"User-Agent": BROWSER_HEADERS["User-Agent"]}
  )
  with urllib.request.urlopen(req, timeout=10, context=SSL_CONTEXT) as res:
    body = res.read().decode("utf-8")
    result = json.loads(body)
    return "".join([part[0] for part in result[0] if part[0]])


def translate_with_mymemory(text: str) -> str:
  """구글 번역이 클라우드 IP에서 차단될 때 사용하는 무료 백업 번역 API"""
  encoded = urllib.parse.quote(text)
  url = f"https://api.mymemory.translated.net/get?q={encoded}&langpair=ja|ko"
  req = urllib.request.Request(
      url, headers={"User-Agent": BROWSER_HEADERS["User-Agent"]}
  )
  with urllib.request.urlopen(req, timeout=10, context=SSL_CONTEXT) as res:
    body = res.read().decode("utf-8")
    result = json.loads(body)
    return result.get("responseData", {}).get("translatedText", "")


def translate_jp_to_ko(text: str, is_item: bool = False) -> str:
  if not text:
    return ""

  clean_src = text.strip()

  # 1. 행운 아이템이 사전에 정확히 일치하면 즉시 반환
  if is_item and clean_src in ITEM_DICTIONARY:
    return ITEM_DICTIONARY[clean_src]

  # 전각 알파벳(ＵＰ, ＮＧ 등)을 반각으로 정규화해 번역 정확도 향상
  normalized = (
      clean_src.replace("ＵＰ", "UP")
      .replace("ＮＧ", "NG")
      .replace("ＧＯＯＤ", "GOOD")
      .replace("ＯＫ", "OK")
  )

  translated = ""

  # 2. 1차 시도: Google Translate
  try:
    translated = translate_with_google(normalized)
  except Exception:
    translated = ""

  # 3. 2차 폴백: 실패했거나 일본어가 그대로 남아있으면 MyMemory API 호출
  if not translated or contains_japanese(translated):
    try:
      backup = translate_with_mymemory(normalized)
      if backup and not contains_japanese(backup):
        translated = backup
    except Exception:
      pass

  if not translated:
    return clean_src

  if is_item:
    return translated.strip()

  return clean_korean_tone(translated)


def parse_ohaasa_json_exact(data) -> tuple:
  horoscope_data = data[0] if isinstance(data, list) else data
  details = horoscope_data.get("detail", [])
  today_ymd = datetime.now().strftime("%Y%m%d")
  raw_date = str(horoscope_data.get("onair_date", today_ymd))

  if len(raw_date) == 8 and raw_date.isdigit():
    target_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"
  else:
    target_date = datetime.now().strftime("%Y-%m-%d")

  records = []
  for item in details:
    raw_code = item.get("horoscope_st") or item.get("horoscope_cd") or ""
    code = str(raw_code).strip().zfill(2)
    kor_sign = CODE_TO_KOR.get(code)
    if not kor_sign:
      continue

    rank = int(item.get("ranking_no", 0))
    raw_text = item.get("horoscope_text", "")

    parts = [p.strip() for p in raw_text.split("\t") if p.strip()]
    if len(parts) >= 2:
      # 구절들을 줄바꿈(\n)으로 합쳐 별자리당 1회만 호출 (속도 향상 + 차단 방지)
      combined_jp = "\n".join(parts[:-1])
      desc_raw = translate_jp_to_ko(combined_jp, is_item=False)
      desc_ko = desc_raw.replace("\n", " ")
      lucky_ko = translate_jp_to_ko(parts[-1], is_item=True)
    elif len(parts) == 1:
      desc_ko = translate_jp_to_ko(parts[0], is_item=False)
      lucky_ko = "정보 없음"
    else:
      desc_ko = ""
      lucky_ko = "정보 없음"

    # 번역 API 연속 호출 차단 방지를 위한 짧은 간격
    time.sleep(0.15)

    records.append({
        "sign": kor_sign,
        "rank": rank,
        "description": desc_ko,
        "lucky_item": lucky_ko,
    })

  return target_date, records


def fetch_and_save_ohaasa() -> bool:
  try:
    req_json = urllib.request.Request(
        HOROSCOPE_JSON_URL, headers=BROWSER_HEADERS
    )
    with urllib.request.urlopen(
        req_json, timeout=20, context=SSL_CONTEXT
    ) as res:
      raw_str = res.read().decode("utf-8", errors="ignore")
      data = json.loads(raw_str)

    target_date, records = parse_ohaasa_json_exact(data)
    if records:
      save_ohaasa_records(target_date, records)
      return True

    st.error("데이터 파싱에 실패했습니다.")
    return False

  except Exception as e:
    st.error(f"JSON 요청 오류: {e}")
    return False


@st.cache_data(ttl=3600)
def fetch_naver_horoscope(sign: str) -> dict:
  query = urllib.parse.quote(f"{sign} 운세")
  url = f"https://search.naver.com/search.naver?query={query}"
  ua = BROWSER_HEADERS["User-Agent"]
  req = urllib.request.Request(url, headers={"User-Agent": ua})

  default_data = {
      "오늘": {
          "총운": (
              f"오늘 {sign}는 주변과의 조화가 돋보이는 하루입니다. "
              "작은 변화에 유연하게 대처하세요."
          ),
          "재물운": (
              "불필요한 지출을 줄이고 계획적인 소비를 유지하면 "
              "금전 흐름이 안정됩니다."
          ),
          "학업·시험운": (
              "집중력이 높아지는 시간대입니다. "
              "핵심 개념 위주로 정리하면 좋은 성과가 있습니다."
          ),
      },
      "내일": {
          "총운": (
              "새로운 아이디어가 떠오르는 날입니다. "
              "망설이던 일을 시작해 보세요."
          ),
          "재물운": (
              "예상치 못한 소소한 이득이나 기분 좋은 선물이 따를 수 있습니다."
          ),
          "학업·시험운": (
              "동료나 친구와 함께 공부하면 시너지 효과가 크게 나타납니다."
          ),
      },
      "이주": {
          "총운": (
              "주 초반에는 차분히 준비하고, "
              "후반으로 갈수록 추진력을 발휘하는 흐름입니다."
          ),
          "재물운": (
              "큰 투자보다는 현재 자산을 지키는 보수적인 접근이 유리합니다."
          ),
          "학업·시험운": (
              "꾸준한 반복 학습이 빛을 발합니다. 오답 노트를 꼼꼼히 점검하세요."
          ),
      },
      "이달": {
          "총운": (
              "대인관계가 넓어지고 새로운 기회가 찾아오는 한 달입니다. "
              "긍정적인 태도를 유지하세요."
          ),
          "재물운": (
              "수입과 지출의 균형이 잘 맞아가며, "
              "장기적인 저축 계획을 세우기 좋습니다."
          ),
          "학업·시험운": (
              "목표한 바를 달성하기에 충분한 에너지가 모이는 시기입니다."
          ),
      },
  }

  try:
    with urllib.request.urlopen(req, timeout=10, context=SSL_CONTEXT) as res:
      html = res.read().decode("utf-8", errors="ignore")
      pattern = r'class="text _cs_fortune_text"[^>]*>(.*?)</p>'
      match = re.search(pattern, html, re.DOTALL)
      if match:
        clean_text = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        if clean_text:
          default_data["오늘"]["총운"] = clean_text
  except Exception:
    pass

  return default_data


# ---------------------------------------------------------
# UI 레이아웃 구성
# ---------------------------------------------------------
init_db()

with st.sidebar:
  st.header("1. 내 정보 & 운세 설정")

  birth_date = st.date_input(
      "생일을 선택하세요",
      value=date(2000, 1, 1),
      min_value=date(1940, 1, 1),
      max_value=date.today(),
  )
  my_sign = get_zodiac_from_birthday(birth_date)
  sign_meta = ZODIAC_INFO[my_sign]

  st.info(
      f"**내 별자리:** {sign_meta['symbol']} {my_sign} ({sign_meta['dates']})"
  )
  st.divider()

  fortune_source = st.selectbox("운세 종류 선택", ["오하아사", "네이버 운세"])
  st.divider()

  if st.button(
      "🔄 오늘의 오하아사 최신 데이터 수집", use_container_width=True
  ):
    with st.spinner("오하아사 데이터를 가져와 번역 중입니다..."):
      if fetch_and_save_ohaasa():
        st.success("수집 및 DB 저장 완료!")
        st.rerun()

col_left, col_right = st.columns([1, 1.4], gap="large")

with col_left:
  st.subheader("✨ astrology")
  with st.container(border=True):
    st.markdown(
        f"""
        <div style="text-align: center; padding: 20px 0;">
            <div style="font-size: 80px; line-height: 1.1;">
                {sign_meta['symbol']}
            </div>
            <h2 style="margin: 10px 0 4px 0;">{my_sign}</h2>
            <p style="color: gray; margin: 0;">
                {sign_meta['eng'].upper()} ({sign_meta['dates']})
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.divider()
    st.markdown("**📌 오늘 운세 번역본**")

    conn = sqlite3.connect(DB_PATH)
    latest_query = """
        SELECT * FROM ohaasa_history
        WHERE sign = ?
        ORDER BY date DESC
        LIMIT 1
    """
    latest_df = pd.read_sql_query(latest_query, conn, params=(my_sign,))
    conn.close()

    if not latest_df.empty:
      row = latest_df.iloc[0]
      st.success(f"[{row['date']}] 오하아사 순위: **{row['rank']}위**")
      st.write(row["description"])
      st.caption(f"🔑 행운의 열쇠: {row['lucky_item']}")
    else:
      st.info(
          "아직 수집된 데이터가 없습니다. "
          "왼쪽 사이드바의 **[오늘의 오하아사 최신 데이터 수집]** 버튼을 눌러주세요."
      )

with col_right:
  if fortune_source == "오하아사":
    st.subheader("🌅 오하아사 운세 & 아카이브")

    view_mode = st.radio(
        "보기 모드 선택",
        ["특정 날짜 선택 조회", "내 별자리 역대 기록 보기"],
        horizontal=True,
    )

    if view_mode == "특정 날짜 선택 조회":
      conn = sqlite3.connect(DB_PATH)
      dates_query = """
          SELECT DISTINCT date
          FROM ohaasa_history
          ORDER BY date DESC
      """
      saved_dates = pd.read_sql_query(dates_query, conn)["date"].tolist()
      conn.close()

      if saved_dates:
        selected_date = st.selectbox("특정 날짜 선택", saved_dates)
        day_df = load_ohaasa_by_date(selected_date)

        my_row = day_df[day_df["sign"] == my_sign]
        if not my_row.empty:
          r = my_row.iloc[0]
          with st.container(border=True):
            st.markdown(
                f"### 🏆 {selected_date} {my_sign} 순위: **{r['rank']}위**"
            )
            st.write(f"**운세 설명:** {r['description']}")
            st.write(f"**행운의 열쇠:** {r['lucky_item']}")

        with st.expander("해당 날짜 전체 12별자리 순위 보기"):
          renamed_df = day_df[
              ["rank", "sign", "lucky_item", "description"]
          ].rename(
              columns={
                  "rank": "순위",
                  "sign": "별자리",
                  "lucky_item": "행운의 열쇠",
                  "description": "운세 설명",
              }
          )
          st.dataframe(
              renamed_df,
              use_container_width=True,
              hide_index=True,
          )
      else:
        st.warning("저장된 데이터가 없습니다. 먼저 오늘의 운세를 수집해 주세요.")

    else:
      st.markdown(f"#### 📜 {my_sign} 역대 기록 모아보기")
      history_df = load_sign_history(my_sign)
      if not history_df.empty:
        st.dataframe(
            history_df[["날짜", "순위", "물건", "운세설명"]],
            use_container_width=True,
            hide_index=True,
        )
      else:
        st.info("아직 누적된 역대 기록이 없습니다.")

  elif fortune_source == "네이버 운세":
    st.subheader(f"💚 네이버 운세 ({my_sign})")
    naver_data = fetch_naver_horoscope(my_sign)

    period_tabs = st.tabs(["오늘", "내일", "이주", "이달"])
    periods = ["오늘", "내일", "이주", "이달"]

    for tab, period in zip(period_tabs, periods):
      with tab:
        category = st.radio(
            f"{period} 세부 운세 선택",
            ["총운", "재물운", "학업·시험운"],
            horizontal=True,
            key=f"cat_{period}",
        )
        with st.container(border=True):
          st.markdown(f"**[{period}의 {category}]**")
          st.write(naver_data[period][category])
