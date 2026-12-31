"""Số đo vận hành: định dạng văn bản Prometheus.
import_validate_seconds đo trong tiến trình API; các bộ đếm job, thư và tài khoản xóa lấy từ CSDL nên đúng cả khi worker chạy ở tiến trình riêng."""
import threading


class _Summary:
    def __init__(self):
        self._lock = threading.Lock()
        self.count = 0
        self.total = 0.0
        self.max = 0.0

    def observe(self, seconds):
        with self._lock:
            self.count += 1
            self.total += seconds
            self.max = max(self.max, seconds)

    def snapshot(self):
        with self._lock:
            return self.count, self.total, self.max


import_validate = _Summary()


def render(stats):
    count, total, biggest = import_validate.snapshot()
    lines = [
        '# HELP import_validate_seconds Thời gian đọc và kiểm tra một tệp danh sách (NF-01 yêu cầu <= 15 giây)',
        '# TYPE import_validate_seconds summary',
        f'import_validate_seconds_count {count}',
        f'import_validate_seconds_sum {total:.6f}',
        f'import_validate_seconds_max {biggest:.6f}',
        '# HELP jobs_total Số tác vụ nền theo loại và trạng thái',
        '# TYPE jobs_total gauge',
    ]
    lines += [f'jobs_total{{type="{j["jobType"]}",status="{j["status"]}"}} {j["n"]}' for j in stats['jobCounts']]
    lines += ['# HELP notices_total Số thư PL.01 theo kết quả', '# TYPE notices_total gauge']
    lines += [f'notices_total{{result="{k}"}} {v}' for k, v in sorted(stats['noticeCounts'].items())]
    lines += ['# HELP account_deletions_total Số tài khoản đã bị xóa', '# TYPE account_deletions_total gauge',
              f'account_deletions_total {stats["accountsByStatus"].get("DELETED", 0)}']
    return '\n'.join(lines) + '\n'
