import cv2
import numpy as np
import time
import winsound
from datetime import datetime
from ultralytics import YOLO
from discord_webhook import DiscordWebhook, DiscordEmbed

# --- 1. CẤU HÌNH ---
model = YOLO("yolov8s.pt") 
WEBHOOK_URL = "https://discord.com/api/webhooks/1466755203649765543/2ZUm3diTjay9MnRiWxDWzx2NoP70IOBA1bdPFem7X2xB_q6zz4eKLKLgssiy1t6yBbM3"
cap = cv2.VideoCapture(0)

# Danh mục vật thể
WEAPON_IDS = [43, 76, 34, 36, 73, 41, 44, 45] 
VEHICLE_IDS = [2, 3, 5, 7] 

# Cấu hình ngưỡng
MAX_PEOPLE_LIMIT = 0
TIME_WAIT = 10 

timers = {'crowd': None, 'emergency': None}
emergency_active = False
emergency_type = ""
last_sent = 0

def send_alert(title, desc, frame, priority="KHẨN CẤP"):
    global last_sent
    if time.time() - last_sent > 15:
        time_now = datetime.now().strftime("%H:%M:%S %d/%m/%Y")
        # Đóng dấu bằng chứng thực tế
        cv2.putText(frame, f"EVIDENCE: {time_now}", (20, 50), 0, 0.8, (0, 0, 255), 2)
        
        img_path = "evidence.jpg"
        cv2.imwrite(img_path, frame)
        
        webhook = DiscordWebhook(url=WEBHOOK_URL, content=f"🚨 **BÁO ĐỘNG {priority}**")
        embed = DiscordEmbed(title=title, description=desc, color="ff0000")
        embed.add_embed_field(name="Thời gian", value=time_now)
        
        with open(img_path, "rb") as f:
            webhook.add_file(file=f.read(), filename="evidence.jpg")
        webhook.add_embed(embed)
        webhook.execute()
        last_sent = time.time()
        print(f"🔥 ĐÃ GỬI BÁO ĐỘNG: {title}")

# --- 2. VÒNG LẶP XỬ LÝ ---
while True:
    ret, frame = cap.read()
    if not ret: break
    now = time.time()
    real_time = datetime.now().strftime("%H:%M:%S %d/%m/%Y")

    # --- TỐI ƯU BAN ĐÊM (CLAHE) ---
    if np.mean(frame) < 85:
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l = cv2.createCLAHE(clipLimit=3.0).apply(l)
        frame = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)

    results = model(frame, conf=0.25, iou=0.45, imgsz=640, verbose=False)
    annotated_frame = frame.copy()
    list_p, list_w, list_v = [], [], []

    for r in results:
        for box in r.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            cls = int(box.cls[0]); label = model.names[cls]
            center = (x1 + (x2-x1)//2, y1 + (y2-y1)//2)
            w, h = x2-x1, y2-y1
            
            if cls in WEAPON_IDS:
                list_w.append(label)
                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (0, 0, 255), 4)
            elif label == "person":
                list_p.append({'center': center, 'w': w, 'h': h, 'standing': h > w})
                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            elif cls in VEHICLE_IDS or label == 'motorcycle':
                list_v.append({'center': center, 'w': w, 'h': h})

    # Hiển thị đồng hồ thời gian thực
    cv2.putText(annotated_frame, real_time, (frame.shape[1]-280, 40), 0, 0.7, (255, 255, 255), 2)

    # --- HỆ THỐNG LOGIC PHẢN BIẾN ---

    # KỊCH BẢN 1: HÙNG KHÍ (ƯU TIÊN CAO NHẤT - GỬI NGAY)
    if list_w:
        winsound.Beep(3000, 700)
        send_alert("HÙNG KHÍ NGUY HIỂM", f"Phát hiện: {', '.join(list_w)}", annotated_frame, "CỰC NGUY HIỂM")

    else:
        # KỊCH BẢN 2 & 3: TAI NẠN & CƯỚP GIẬT (HÚ CÒI 10S -> CHECK NGƯỜI GIÚP)
        has_accident = False
        has_robbery = False
        
        # Check tai nạn
        for v in list_v:
            if v['w'] > v['h']: # Xe đổ
                for p in list_p:
                    if not p['standing'] and np.linalg.norm(np.array(v['center']) - np.array(p['center'])) < 250:
                        has_accident = True
        
        # Check cướp giật
        if len(list_p) >= 2:
            for i in range(len(list_p)):
                for j in range(i+1, len(list_p)):
                    dist = np.linalg.norm(np.array(list_p[i]['center']) - np.array(list_p[j]['center']))
                    if dist < 75 and (not list_p[i]['standing'] or not list_p[j]['standing']):
                        has_robbery = True

        if has_accident or has_robbery:
            if not emergency_active:
                emergency_active = True
                timers['emergency'] = now
                emergency_type = "CUOP GIAT" if has_robbery else "TAI NAN"

            elapsed = now - timers['emergency']
            if elapsed <= TIME_WAIT:
                winsound.Beep(2000, 200) # Còi hú báo động
                cv2.putText(annotated_frame, f"KIEM TRA {emergency_type}: {int(TIME_WAIT-elapsed)}s", (20, 100), 0, 1, (0,0,255), 3)
            else:
                helpers = [p for p in list_p if p['standing']]
                if len(helpers) == 0:
                    send_alert(f"BÁO ĐỘNG {emergency_type}", "Hú còi 10s không có người giúp đỡ.", annotated_frame)
                    emergency_active = False
                else:
                    cv2.putText(annotated_frame, "DA CO NGUOI HO TRO", (20, 150), 0, 1, (0, 255, 0), 2)
                    emergency_active = False
        else:
            emergency_active = False

        # KỊCH BẢN 4: ĐÁM ĐÔNG (NHẮC NHỞ GIẢI TÁN -> SAU 10S GỬI TIN)
        if len(list_p) > MAX_PEOPLE_LIMIT and not emergency_active:
            winsound.Beep(800, 100) # Tiếng kêu trầm nhắc nhở
            if timers['crowd'] is None: timers['crowd'] = now
            elapsed_c = now - timers['crowd']
            
            # Hiển thị đếm ngược giải tán đám đông
            cv2.putText(annotated_frame, f"DAM DONG: GIAI TAN TRUOC {int(TIME_WAIT-elapsed_c)}s", (20, 200), 0, 0.7, (255, 255, 0), 2)
            
            if elapsed_c > TIME_WAIT:
                send_alert("ĐÁM ĐÔNG QUÁ TẢI", f"Vi phạm ngưỡng {len(list_p)} người.", annotated_frame, "TRẬT TỰ")
                timers['crowd'] = now # Reset để báo đợt tiếp theo nếu vẫn đông
        else:
            timers['crowd'] = None

    cv2.imshow("MO DUC 2 - HE THONG TOAN DIEN", annotated_frame)
    if cv2.waitKey(1) & 0xFF == ord('q'): break

cap.release()
cv2.destroyAllWindows()
