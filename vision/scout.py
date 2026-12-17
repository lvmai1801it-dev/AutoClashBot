"""Xác minh nút, HUD trinh sát, phí Gold và dấu bản đồ trên ảnh hiện tại."""
import cv2
import numpy as np


def camera_stamp(screen):
    """Thu nhỏ vùng bản đồ để so sánh độ ổn định giữa các frame sau thao tác zoom."""
    return cv2.resize(screen.gray[160:535,86:811], (90,46), interpolation=cv2.INTER_AREA)

def scout_buttons(screen):
    """Chỉ trả cặp nút Next/End Battle khi cả hai mẫu trinh sát hiện rõ."""
    end = screen.locate("r412_end", (18,578,119,613), .94)
    next_button = screen.locate("r4_next", (756,548,836,581), .92)
    if end and next_button:
        return next_button, end
    return None

def scout_next_cost_is_gold(screen, point):
    """Xác minh màu đồng vàng dưới chữ Next, không bấm nếu phí không rõ."""
    x,y = point
    b,g,r = screen.bgr[y+15:min(y+65,732),max(0,x-25):min(x+72,860)].astype(np.int16).transpose(2,0,1)
    return np.count_nonzero((r>220)&(g>155)&(g<233)&(b<77)&(g-b>100)) >= 25

def scout_clear(screen):
    """Xác minh icon vàng/tím/dầu không bị mây làm bạc màu trên HUD 860×732."""
    for i,y in enumerate((63,93,123)):
        b,g,r = screen.bgr[y+12:y+19,29:36].astype(np.int16).transpose(2,0,1)
        masks = ((r>=200)&(g>=140)&(r-b>=130), (b>=175)&(r>=145)&(b-g>=115),
                 (b<135)&(g<90)&(r<135))
        if np.count_nonzero(masks[i]) < 25:
            return False
    return True
