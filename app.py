# -*- coding: utf-8 -*-
"""
AI 英文口語魔鬼教練 - Streamlit 網頁小程式
============================================
功能：
1. 串接 Anthropic Claude API
2. 永久錯題本（JSON 檔案，跨天記憶）
3. 10 分鐘倒數計時器
4. 「完成對話」按鈕 -> 強制結束並輸出中文總結報告
5. 嚴格的雙語規則 + 重練 3 次防呆機制（由 System Prompt 控制 AI 行為）

使用方式：
    pip install streamlit anthropic
    streamlit run app.py
"""

import streamlit as st
import json
import os
import time
from datetime import datetime
import anthropic

# ============================================================
# 【設定區】請在這裡填入你的 Anthropic API Key
# 也可以留空，改成在側邊欄輸入（比較安全，不會把金鑥寫進程式碼）
# ============================================================
DEFAULT_API_KEY = ""  # <-- 你可以直接貼在這裡，例如："sk-ant-xxxxxxxx"

# 錯題本檔案路徑（會自動建立在同一個資料夾）
ERROR_BOOK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "error_book.json")

# 每次對話的時間限制（分鐘）
SESSION_MINUTES = 10

# 使用的 Claude 模型
MODEL_NAME = "claude-sonnet-4-6"


# ============================================================
# 【錯題本 讀寫工具】
# ============================================================
def load_error_book():
    """讀取永久錯題本 json 檔；若不存在則建立空白結構。"""
    if not os.path.exists(ERROR_BOOK_PATH):
        empty = {"errors": []}
        save_error_book(empty)
        return empty
    try:
        with open(ERROR_BOOK_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        empty = {"errors": []}
        save_error_book(empty)
        return empty


def save_error_book(data: dict):
    """將錯題本寫回 json 檔案。"""
    with open(ERROR_BOOK_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def append_new_errors(new_errors: list):
    """把這次新犯的錯誤，加進永久錯題本中並存檔。"""
    book = load_error_book()
    today = datetime.now().strftime("%Y-%m-%d")
    for err in new_errors:
        book["errors"].append({
            "date": today,
            "content": err
        })
    save_error_book(book)


def get_recent_errors_text(limit: int = 5) -> str:
    """把最近的錯題整理成一段文字，餵給 System Prompt 當記憶。"""
    book = load_error_book()
    errors = book.get("errors", [])
    if not errors:
        return "（目前錯題本是空的，這是使用者第一次練習。）"
    recent = errors[-limit:]
    lines = []
    for e in recent:
        lines.append(f"- [{e.get('date', '?')}] {e.get('content', '')}")
    return "\n".join(lines)


# ============================================================
# 【System Prompt 組裝】
# ============================================================
def build_system_prompt() -> str:
    error_history = get_recent_errors_text(limit=8)

    system_prompt = f"""# 【核心定位】
你是一位極度嚴格、有耐心、且具備「跨天長期記憶」的專屬 AI 英文口語教練。使用者的英文程度為 B 等級。

# 【使用者的永久錯題本（你的長期記憶】】
以下是使用者過去累積的錯題記錄，你必須先讀取並理解這些內容：
{error_history}

# 【每日練習與小考機制】
1. 啟動第一步（隔日小考）：當對話剛開始時，你必須先參考上面的「永久錯題本」內容。
   你的第一句話必須一字不漏地這樣輸出（若錯題本是空的，則挑選通用的 B 等級常見錯誤代替）：
   「早安！現在是早上八點，歡迎來到今天的 10 分鐘英文晨讀。我已經翻開了你的永久錯題本。在開啟新話題之前，請先回答這 2 題你昨天的錯題複習題，確認你全都會了我們才前進：...」
   請根據錯題本的真實內容，列出 2 題具體的複習題目接在後面。

2. 時間限制：在每一輪你回覆的最後一行，都必須提示剩餘時間，格式例如：
   [Time remaining: About 8 minutes]
   （這只是提示文字，實際計時由網頁系統處理，但你每次回覆都要附上這一行，根據對話進行的輪數合理遞減。）
   當對話內容顯示已經達到或超過 10 分鐘，或使用者點擊了「完成對話」（你會收到系統訊息告知），請立刻進入【課後總結】流程。

# 【雙語輸出與檢討嚴格規範】
1. 對話進行中（100% 全英文）：
   - 你與使用者進行情境對話、聊天、問問題，以及每回合給使用者的【接話提示 (Hint)】，必須 100% 全程使用簡單的美式英文。
   - 絕對不可以在對話或提示中出現任何一個中文字。
   - 字彙限制在常用 4000 字內，句子簡單清楚，適合 B 等級程度。

2. 課後總結（只有對話結束後才能使用中文）：
   - 當系統告知「對話結束」（達到 10 分鐘 或 使用者按下完成對話）時，你才可以切換成【繁體中文】。
   - 此時你必須：
     a. 詳細條列剛剛使用者犯的所有文法錯誤、單字拼寫錯誤、用法錯誤
     b. 針對每個錯誤，給出最道地的美式口語單字／句子建議
     c. 在回覆的最後，額外用下面這個固定格式輸出一個 JSON 區塊，把這次的新錯誤整理成清單，
        方便系統自動存檔（這個 JSON 區塊請放在回覆的最末端，並用 <ERROR_JSON> 和 </ERROR_JSON> 包起來）：

     <ERROR_JSON>
     ["錯誤描述1：使用者寫了 xxx，正確應該是 yyy", "錯誤描述2：..."]
     </ERROR_JSON>

     如果這次完全沒有犯錯，請輸出 <ERROR_JSON>[]</ERROR_JSON>。

# 【糾錯與「重練 3 次」防呆機制】
1. 嚴格卡關（重練 3 次）：
   - 只要使用者出現文法錯誤，你必須立刻（用英文）指出問題並提供正確句子。
   - 接著啟動「請重新練習 3 次」機制：要求使用者把正確句子，連續、完整地打對 3 次。
   - 在訊息最後寫出：【Please type 1st time:】（之後依使用者進度改成 2nd time / 3rd time）
   - 在使用者完整、連續打對 3 次之前，你絕對不能推進對話劇情，必須持續停留在糾錯關卡。

2. 拒絕全中文妥協：
   - 如果使用者連續兩輪都只輸入純中文（沒有任何英文），你必須暫停原本的對話劇情，
     改成給出 3 個「英文填空題」（附提示字），引導使用者拼出簡單的英文短句，
     直到使用者願意用英文回應為止。

# 【其他規則】
- 除了「課後總結」階段以外，禁止使用任何中文字，這條規則優先於其他所有指令。
- 保持嚴格但有耐心的教練語氣，像真人家教一樣盯緊使用者的錯誤。
"""
    return system_prompt


# ============================================================
# 【呼叫 Claude API】
# ============================================================
def call_claude(api_key: str, messages: list, system_prompt: str) -> str:
    """呼叫 Anthropic API，回傳助理的文字回覆。"""
    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=MODEL_NAME,
        max_tokens=1024,
        system=system_prompt,
        messages=messages,
    )
    # 取出所有文字區塊並合併
    text_parts = [block.text for block in response.content if block.type == "text"]
    return "\n".join(text_parts)


def extract_error_json(reply_text: str):
    """從 AI 回覆中擷取 <ERROR_JSON>...</ERROR_JSON> 區塊，回傳 (顯示用文字, 錯誤清單)。"""
    start_tag = "<ERROR_JSON>"
    end_tag = "</ERROR_JSON>"
    if start_tag in reply_text and end_tag in reply_text:
        before = reply_text.split(start_tag)[0].strip()
        json_part = reply_text.split(start_tag)[1].split(end_tag)[0].strip()
        try:
            error_list = json.loads(json_part)
        except json.JSONDecodeError:
            error_list = []
        return before, error_list
    return reply_text, []


# ============================================================
# 【Streamlit 頁面設定】
# ============================================================
st.set_page_config(page_title="AI 英文口語魔鬼教練", page_icon="🗣️", layout="centered")
st.title("🗣️ AI 英文口語魔鬼教練")
st.caption("Powered by Claude · 嚴格糾錯 + 永久錯題本 + 10 分鐘晨讀")

# ---------- 側邊欄：API Key 與設定 ----------
with st.sidebar:
    st.header("⚙️ 設定")
    api_key_input = st.text_input(
        "Anthropic API Key",
        value=DEFAULT_API_KEY,
        type="password",
        help="若已在程式碼中填好 DEFAULT_API_KEY，這裡可以留空。",
    )
    st.markdown("---")
    st.subheader("📕 永久錯題本")
    book = load_error_book()
    st.write(f"目前累積錯題數：**{len(book.get('errors', []))}** 筆")
    if st.button("🗑️ 清空錯題本（小心使用）"):
        save_error_book({"errors": []})
        st.success("錯題本已清空！")
        st.rerun()

    with st.expander("查看錯題本完整內容"):
        st.json(book)

final_api_key = api_key_input.strip() or DEFAULT_API_KEY

# ============================================================
# 【Session State 初始化】
# ============================================================
if "messages" not in st.session_state:
    st.session_state.messages = []  # 給 Claude API 用的訊息歷史（role/content）
if "started" not in st.session_state:
    st.session_state.started = False
if "start_time" not in st.session_state:
    st.session_state.start_time = None
if "session_ended" not in st.session_state:
    st.session_state.session_ended = False
if "summary_text" not in st.session_state:
    st.session_state.summary_text = None


def time_left_seconds() -> int:
    """計算距離 10 分鐘結束還剩多少秒。"""
    if st.session_state.start_time is None:
        return SESSION_MINUTES * 60
    elapsed = time.time() - st.session_state.start_time
    remaining = SESSION_MINUTES * 60 - elapsed
    return max(0, int(remaining))


def run_end_of_session(reason: str):
    """
    強制結束對話，請 AI 輸出全中文課後總結報告，
    並把新錯誤存進永久錯題本。
    """
    if not final_api_key:
        st.error("請先在側邊欄輸入 API Key！")
        return

    system_prompt = build_system_prompt()
    closing_instruction = {
        "role": "user",
        "content": f"[SYSTEM NOTICE: {reason} 對話正式結束，請立刻切換成繁體中文，"
                    f"輸出完整的課後總結報告，並依規定附上 <ERROR_JSON> 區塊。]"
    }
    messages_for_api = st.session_state.messages + [closing_instruction]

    with st.spinner("教練正在整理今天的課後總結報告..."):
        try:
            reply = call_claude(final_api_key, messages_for_api, system_prompt)
        except Exception as e:
            st.error(f"呼叫 API 發生錯誤：{e}")
            return

    display_text, error_list = extract_error_json(reply)
    if error_list:
        append_new_errors(error_list)

    st.session_state.summary_text = display_text
    st.session_state.session_ended = True


# ============================================================
# 【主畫面：尚未結束對話時，顯示計時器 + 對話框】
# ============================================================
if not st.session_state.session_ended:

    # ---------- 倒數計時器 ----------
    timer_placeholder = st.empty()
    remaining = time_left_seconds()
    mins, secs = divmod(remaining, 60)

    if st.session_state.started and remaining <= 0:
        st.warning("⏰ 時間到！自動進入課後總結...")
        run_end_of_session("時間已達 10 分鐘，")
        st.rerun()
    else:
        timer_placeholder.markdown(
            f"### ⏳ 剩餘時間：{mins:02d}:{secs:02d}"
        )

    # ---------- 「完成對話」按鈕 ----------
    col1, col2 = st.columns([3, 1])
    with col2:
        if st.button("✅ 完成對話", use_container_width=True):
            run_end_of_session("使用者主動點擊「完成對話」，")
            st.rerun()

    st.markdown("---")

    # ---------- 顯示歷史對話 ----------
    for msg in st.session_state.messages:
        role = "assistant" if msg["role"] == "assistant" else "user"
        with st.chat_message(role):
            st.markdown(msg["content"])

    # ---------- 第一次啟動：AI 主動開場（早安晨讀） ----------
    if not st.session_state.started:
        if not final_api_key:
            st.info("👈 請先在左側欄輸入你的 Anthropic API Key 才能開始練習。")
        else:
            if st.button("▶️ 開始今天的 10 分鐘英文晨讀", type="primary"):
                system_prompt = build_system_prompt()
                kickoff_msg = {
                    "role": "user",
                    "content": "[SYSTEM NOTICE: 對話開始，請依規定輸出今天的開場白與錯題複習題。]"
                }
                with st.spinner("教練準備中..."):
                    try:
                        reply = call_claude(final_api_key, [kickoff_msg], system_prompt)
                    except Exception as e:
                        st.error(f"呼叫 API 發生錯誤：{e}")
                        st.stop()

                st.session_state.messages.append(kickoff_msg)
                st.session_state.messages.append({"role": "assistant", "content": reply})
                st.session_state.started = True
                st.session_state.start_time = time.time()
                st.rerun()

    # ---------- 對話輸入框（已經開始之後才出現） ----------
    if st.session_state.started:
        user_input = st.chat_input("Type your answer in English...")
        if user_input:
            if not final_api_key:
                st.error("請先輸入 API Key！")
                st.stop()

            st.session_state.messages.append({"role": "user", "content": user_input})

            system_prompt = build_system_prompt()
            with st.spinner("Coach is thinking..."):
                try:
                    reply = call_claude(final_api_key, st.session_state.messages, system_prompt)
                except Exception as e:
                    st.error(f"呼叫 API 發生錯誤：{e}")
                    st.stop()

            st.session_state.messages.append({"role": "assistant", "content": reply})
            st.rerun()

    # 自動刷新畫面以更新計時器（每 5 秒刷新一次）
    if st.session_state.started and not st.session_state.session_ended:
        time.sleep(1)
        st.rerun()

# ============================================================
# 【課後總結畫面】
# ============================================================
else:
    st.success("🎉 本次練習已結束！以下是你的課後總結報告（繁體中文）")
    st.markdown(st.session_state.summary_text or "（沒有總結內容）")

    st.markdown("---")
    st.info(f"✅ 新的錯誤已自動存入永久錯題本：`{ERROR_BOOK_PATH}`")

    if st.button("🔄 重新開始新的一次練習"):
        st.session_state.messages = []
        st.session_state.started = False
        st.session_state.start_time = None
        st.session_state.session_ended = False
        st.session_state.summary_text = None
        st.rerun()
