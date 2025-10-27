import os
import requests
import time
import re
from datetime import datetime

# ===== TOKEN từ biến môi trường Railway =====
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise Exception("Chưa cài biến môi trường BOT_TOKEN trên Railway")
URL = f"https://api.telegram.org/bot{TOKEN}/"

# ===== DỮ LIỆU CƯỢC (RAM) =====
# {user_id: {"name": str, "bets":[(num, stake, region, date)], "raw_total": int, "net_total": int, "date": str}}
bets = {}

# ===== TELEGRAM API =====
def get_updates(offset=None):
    params = {'timeout': 100, 'offset': offset}
    return requests.get(URL + "getUpdates", params=params).json()

def send_message(chat_id, text):
    requests.post(URL + "sendMessage", data={'chat_id': chat_id, 'text': text})

# ===== PARSE TIN CƯỢC =====
def parse_bet_message(text):
    region_match = re.search(r'(Mi[eê]n\s*(Trung|Nam|B[ăa]c))', text, re.IGNORECASE)
    region = region_match.group(1).title() if region_match else "Miền Trung"

    stake = None
    m = re.search(r'duoi\s*(\d+)', text, re.IGNORECASE)
    if m: stake = int(m.group(1))
    else:
        m2 = re.search(r'(?:đơn giá|don gia)\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
        if m2: stake = int(m2.group(1))
    if stake is None: stake = 1000

    numbers = re.findall(r'\b\d{2}\b', text)
    total_raw = len(numbers) * stake         # trước chiết khấu
    total_net = int(total_raw * 0.76)        # số quản trị thu (×0.76)
    return {"numbers": numbers, "stake": stake, "region": region,
            "total_raw": total_raw, "total_net": total_net}

# ===== LƯU CƯỢC =====
def add_bet(user_id, name, text):
    info = parse_bet_message(text)
    today = datetime.now().strftime("%Y-%m-%d")
    if user_id not in bets:
        bets[user_id] = {"name": name, "bets": [], "raw_total": 0, "net_total": 0, "date": today}
    for num in info["numbers"]:
        bets[user_id]["bets"].append((num, info["stake"], info["region"], today))
    bets[user_id]["raw_total"] += info["total_raw"]
    bets[user_id]["net_total"] += info["total_net"]
    return info

# ===== BÁO CÁO THEO NGƯỜI =====
def generate_report():
    if not bets: return "📭 Chưa có dữ liệu cược nào."
    lines = ["📊 *BÁO CÁO THEO NGƯỜI*"]
    for _, data in bets.items():
        nums = ", ".join([n for n,_,_,_ in data["bets"]])
        lines += [f"\n👤 {data['name']}",
                  f"Tổng (trước ×1.00): {data['raw_total']:,}",
                  f"Thành tiền (×0.76): {data['net_total']:,}",
                  f"Số: {nums}"]
    return "\n".join(lines)

# ===== BÁO CÁO TỔNG NGÀY (/tongtien & /tongtien2) =====
def total_of_day(version=1):
    if not bets: return "📭 Chưa có dữ liệu cược nào."
    today = datetime.now().strftime("%Y-%m-%d")
    total_raw = total_net = count = 0
    players = set()
    for _, data in bets.items():
        total_raw += data["raw_total"]; total_net += data["net_total"]
        count += len(data["bets"]); players.add(data["name"])

    if version == 1:
        commission = (total_raw * 0.77) - total_net
        vtxt = "0.76"
    else:
        commission = (total_raw * 0.77) - (total_net * (0.765/0.76))
        vtxt = "0.765"
    commission = round(commission)

    return (f"*📅 BÁO CÁO TỔNG NGÀY {today}*\n"
            f"👥 Người chơi: {len(players)}\n"
            f"🎯 Tổng lượt cược: {count}\n"
            f"💰 Tổng tiền (trước ×1.00): {total_raw:,}\n"
            f"💵 Thành tiền (sau ×{vtxt}): {total_net:,}\n"
            f"✅ Tổng chênh lệch: {total_raw - total_net:,}\n"
            f"💸 Tiền cò = ({total_raw:,} × 0.77) − ({total_net:,} × {vtxt}) = {commission:,}")

# ===== RESET /ketthuc =====
def reset_bets():
    global bets; bets = {}; return "🔄 Đã xóa dữ liệu — bắt đầu tính mới!"

# ===== XỬ LÝ LỆNH =====
def handle_message(msg):
    text = msg.get("text", "") or ""
    chat_id = msg["chat"]["id"]
    user = msg.get("from", {}); uid = user.get("id", 0)
    name = user.get("first_name", "Người chơi")
    t = text.lower().strip()

    if t == "/start":
        send_message(chat_id,
            "🤖 Bot tính tiền hoạt động!\n"
            "• Gửi danh sách số + 'duoi <gia>' hoặc 'Đơn giá: <gia>'\n"
            "• /baocao – báo cáo theo người\n"
            "• /tongtien – tổng ngày (cò: 0.77 - 0.76)\n"
            "• /tongtien2 – tổng ngày (cò: 0.77 - 0.765)\n"
            "• /ketthuc – xóa dữ liệu để tính mới")
        return
    if t == "/baocao":   send_message(chat_id, generate_report()); return
    if t == "/tongtien": send_message(chat_id, total_of_day(1));   return
    if t == "/tongtien2":send_message(chat_id, total_of_day(2));   return
    if t == "/ketthuc":  send_message(chat_id, reset_bets());      return

    info = add_bet(uid, name, text)
    shown77 = int(info["total_raw"] * 0.77)  # hiển thị cho người chơi
    send_message(chat_id,
        f"📩 Đã nhận cược {info['region']}:\n"
        f"Số: {', '.join(info['numbers'])}\n"
        f"Đơn giá: {info['stake']:,}\n"
        f"Tổng = {len(info['numbers'])} × {info['stake']:,} = {info['total_raw']:,}\n"
        f"Thành tiền (×0.77) = {shown77:,}"
    )

# ===== CHẠY BOT =====
def main():
    print("🤖 BOT ĐANG CHẠY…")
    offset = None
    while True:
        try:
            updates = get_updates(offset)
            for upd in updates.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message")
                if msg: handle_message(msg)
        except Exception as e:
            print("Error:", e)
            time.sleep(2)

if __name__ == "__main__":
    main()
