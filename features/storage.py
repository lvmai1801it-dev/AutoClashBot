"""Read-only resource and builder inspection: open HUD information, never buy."""
import logging

from system.clock import now

log = logging.getLogger("coc.STORAGE")
ICONS = (("gold",29),("elixir",66),("dark",103))

class StorageScan:
    def __init__(self, vision, controller):
        self.vision,self.controller = vision,controller
        self.current = self.builders = self.probe = None
        self.maxima = {}
        self.sent = None
        self.closed = False
        self.initial_close = False
        self.started_at = now()

    def fresh(self):
        self.probe = None

    def step(self, frame, cancelled):
        if cancelled():
            return False
        if self.vision.read(frame) != "HOME":
            raise RuntimeError("Đọc sức chứa cần màn làng rõ; không bấm màn khác.")
        if self.current is None:
            found = self.vision.resources()
            if any(found.get(k) is None for k,_ in ICONS):
                if not self.initial_close and any(self.vision.storage_capacity(k) for k,_ in ICONS):
                    self.initial_close = True
                    self.controller.click(516,18,cancelled=cancelled)
                if now()-self.started_at > 5:
                    raise RuntimeError("Không đọc đủ tài nguyên hiện tại; không dùng số đoán.")
                return False
            if found != self.probe:
                self.probe = found
                return False
            self.current,self.builders,self.probe = found,self.vision.builder_status(),None
            log.info("Tài nguyên hiện tại: %s | Builder/Lab/Pet: %s",self.current,self.builders)

        if len(self.maxima) == len(ICONS):
            if not self.closed:
                if self.vision.storage_capacity("dark") is not None:
                    self.controller.click(516,18,cancelled=cancelled)
                self.closed = True
                return False
            log.info("Kết quả sức chứa: %s",self.maxima)
            return True

        key,y = ICONS[len(self.maxima)]
        value = self.vision.storage_capacity(key)
        if self.sent is None:
            self.sent = now()
            if value is None:
                self.controller.click(833,y,cancelled=cancelled)
            return False
        if value is not None and value == self.probe and value >= self.current[key]:
            self.maxima[key] = value
            log.info("%s: %d / %d",key,self.current[key],value)
            self.probe = self.sent = None
        elif now()-self.sent > 4:
            raise RuntimeError(f"Không xác minh được bảng Max của {key}; không bấm lại.")
        else:
            self.probe = value
        return False
