# cmt-tag

Web cục bộ để chuẩn hóa và phân tích cảm xúc bình luận tiếng Việt, phát triển từ bài tập phân loại bình luận về phim. Ba nhãn dự đoán là POS (tích cực), NEG (tiêu cực) và NEU (trung tính).

## Mở web

Cài Python 3.10 trở lên và bấm đúp `Mo_Demo.cmd` trên Windows. Có thể chạy từ thư mục repo bằng lệnh sau rồi mở [web cục bộ](http://127.0.0.1:8768/).

```powershell
py -3 -m src.web_demo --open
```

- **Nhập bình luận** để xem và sao chép văn bản đã chuẩn hóa.
- **Tải tệp** để xử lý Excel (.xlsx), JSON (.json) hoặc JSONL (.jsonl). Excel cần tiêu đề trong 12 dòng đầu. JSON nhận mảng câu hoặc mảng đối tượng như `[{"comment_id":"1","text":"Phim ko hay lắm"}]`. Có thể chỉ định tên cột hoặc trường riêng.
- Kết quả theo dòng hiển thị văn bản trước và sau chuẩn hóa, nhãn nếu chọn mô hình và lý do bỏ qua nếu có. Nút **Tải kết quả JSON** xuất cả số dòng và ID. Giới hạn mỗi tệp là 16 MB và 20.000 dòng.

Chế độ chuẩn hóa dùng thư viện chuẩn Python. Dữ liệu thu thập, danh sách link Facebook thật, snapshot và checkpoint được lưu cục bộ trong `data/` và `outputs/`.

## Bật dự đoán

Dùng Python 3.12 cho môi trường mô hình. Chạy `Khoi_Tao_May_Moi.cmd` để cài thư viện của dự án. Khi có snapshot V2 đã khóa, trỏ web đến thư mục chứa `manifest.json` và các tệp train tương ứng.

```powershell
.\.venv\Scripts\python.exe -m src.web_demo --train-dir outputs\06_Du_lieu_cuoi_V2 --open
```

Web huấn luyện bốn baseline từ snapshot khi khởi động. Để bật thêm PhoBERT và ViSoBERT, đăng nhập bằng `.\.venv\Scripts\python.exe -m modal setup` trong workspace chứa checkpoint và thêm `--bert-receipt <đường-dẫn-biên-nhận>`. Biên nhận và tokenizer phải khớp với snapshot. Web chuẩn hóa và tokenize cục bộ rồi gửi token ID sang Modal để dự đoán.

## Mã nguồn và quy tắc

- [Quy tắc gán nhãn](docs/guidelines/SENTIMENT_GUIDELINE.md) và [quy trình đối soát](docs/annotation/QUY_TRINH_GAN_NHAN.md)
- [Chuẩn hóa V2](scripts/chuan_hoa_binh_luan_v2.py), [ghép snapshot](scripts/prepare_v2_final.py) và [baseline](src/models/core.py)
- [Huấn luyện BERT qua Modal](scripts/train_v2_final.py) và [cấu hình ứng dụng Modal](scripts/modal_web_demo.py)
- [Crawler thử nghiệm](docs/CRAWLER.md) và [mẫu danh sách link](configs/post_urls.example.csv)
