# ⭐ GitStar Weekly

Mỗi **12:00 trưa thứ 6** (giờ VN), GitHub Actions tự lấy các repo tăng sao nhiều nhất tuần từ
[GitHub Trending](https://github.com/trending?since=weekly) và đăng lên GitHub Pages:

- **🔥 Top chung**: 10 repo tăng sao nhiều nhất tuần.
- **🤖 AI & Dev tools**: 10 repo AI / agent / MCP / skill / CLI tiếp theo (không trùng tab trên).

Lịch sử từng tuần được lưu trong `site/data/<YYYY-Www>.json`.

## Cấu trúc

| File | Vai trò |
|---|---|
| `scripts/update.py` | Scrape trending (chung + 11 ngôn ngữ), gọi GitHub API lấy topics/ngày tạo, ghi snapshot tuần |
| `site/index.html` | Trang web tĩnh: chọn tuần, 2 tab, lọc ngôn ngữ |
| `.github/workflows/weekly.yml` | Cron thứ 6 → chạy script → commit → deploy Pages |

## Chạy local

```bash
GITHUB_TOKEN=$(gh auth token) python3 scripts/update.py
python3 -m http.server -d site 8000   # mở http://localhost:8000
```

Chạy tay trên GitHub: tab **Actions → Weekly trending update → Run workflow**.

## Tuỳ chỉnh

Trong `scripts/update.py`: `TOP_N`, `LANGUAGES` (các ngôn ngữ quét thêm), `AI_DEV_TOPICS` / `AI_DEV_REGEX`
(bộ lọc AI/Dev), `NEW_REPO_DAYS` (ngưỡng gắn nhãn 🆕).
