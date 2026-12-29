"""Byte accounting for Python HTTP streams. AK Code consumes the standard rsync meter."""

from collections import deque
import io
import sys
import threading
import time


class TransferMeter:
    """Print a regular rsync-style byte meter for SDK transfers, including retries."""

    def __init__(self, total, initial=0):
        if not 0 <= initial <= total:
            raise ValueError("Invalid transfer size")
        self.total = total
        self.offsets = {}
        self.done = initial
        self.last = time.monotonic()
        self.samples = deque([(self.last, initial)])
        self.lock = threading.Lock()

    def update(self, part, offset):
        with self.lock:
            # A retry rewinds the request body. Count each payload byte only once.
            previous = self.offsets.get(part, 0)
            if offset <= previous:
                return
            if self.done + offset - previous > self.total:
                raise ValueError("Transfer exceeded expected size")
            self.offsets[part] = offset
            self.done += offset - previous
            now = time.monotonic()
            elapsed = now - self.last
            if elapsed < 1 and self.done < self.total:
                return
            # Keep a short trailing window. Multipart requests and small files
            # can otherwise change the apparent ETA by minutes every second.
            while len(self.samples) > 1 and now - self.samples[1][0] >= 8:
                self.samples.popleft()
            started, offset_at_start = self.samples[0]
            speed = (self.done - offset_at_start) / max(now - started, 0.001)
            self.samples.append((now, self.done))
            self.last = now
            minutes, seconds = divmod(int((self.total - self.done) / speed), 60)
            hours, minutes = divmod(minutes, 60)
            rate = (f"{speed / 1048576:.2f}MiB/s" if speed >= 1048576
                    else f"{speed / 1024:.2f}KiB/s" if speed >= 1024 else f"{speed:.0f}B/s")
            print(f"{self.done:,}B  {100 * self.done // self.total}%  "
                  f"{rate}  {hours}:{minutes:02}:{seconds:02}",
                  file=sys.stderr, flush=True)


class UploadBody(io.BytesIO):
    def __init__(self, data, meter, number):
        super().__init__(data)
        self.meter = meter
        self.number = number

    def read(self, size=-1):
        data = super().read(size)
        if data:
            self.meter.update(self.number, self.tell())
        return data
