# Đối soát trên đơn hàng mô phỏng

1000 đơn mỗi lần chạy, 3 lần chạy (seed 0, 1, 2).
Seed 0 là bộ **dev** (đã nhìn kết quả khi sửa cách xếp gợi ý); seed 1, 2 là bộ **test**.
Tỉ lệ các kiểu khách là **giả định**, xem `src/simulate_orders.py`.
Mô phỏng kiểm tra code làm đúng quy tắc trong mọi ca khó và so các cách làm;
nó không cho biết tỉ lệ ngoài đời.

Ba cách: **Tin ảnh bill** (xem số tiền trên bill, đủ là giao);
**Thấy đúng số tiền là giao** (tiền về đúng số tiền thì ghép với đơn cũ nhất chưa giao,
không đọc nội dung); **FakeBill v2**.

## Giao nhầm (giao hàng khi khách chưa trả đủ)

| Cách làm | seed 0 | seed 1 | seed 2 |
| --- | ---: | ---: | ---: |
| Tin ảnh bill | 26 | 33 | 35 |
| Thấy đúng số tiền là giao | 48 | 40 | 59 |
| FakeBill v2 | 0 | 0 | 0 |

### Giao nhầm theo kiểu khách (seed 0)

| Kiểu khách | Tin ảnh bill | Thấy đúng số tiền | FakeBill v2 |
| --- | ---: | ---: | ---: |
| chuyển thiếu | 0 | 26 | 0 |
| bill giả, không chuyển | 26 | 22 | 0 |

## Đơn khách đã trả đủ: bao nhiêu được tự xác nhận

| Seed | Đơn đã trả đủ | FakeBill tự xác nhận | Phải kiểm tra tay | Gợi ý có đơn đúng | Đơn đúng là gợi ý đầu | Tiền bị cộng trùng |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 934 | 87.2% | 120 giao dịch | 100.0% | 56.7% | 0 |
| 1 | 936 | 86.6% | 125 giao dịch | 100.0% | 56.8% | 0 |
| 2 | 916 | 84.9% | 138 giao dịch | 100.0% | 58.0% | 0 |

### Vì sao không tự xác nhận được (seed 0)

| Kiểu khách | Số đơn |
| --- | ---: |
| quên ghi mã | 56 |
| gõ sai 1 ký tự | 28 |
| nội dung bị cắt | 20 |
| đảo 2 ký tự | 16 |

Các đơn này KHÔNG bị giao nhầm: tiền nằm trong hàng chờ,
chủ shop xem gợi ý rồi gán bằng tay.

### Gợi ý đầu tiên có đúng đơn không, theo kiểu khách (seed 0)

| Kiểu khách | Gợi ý đầu đúng | Số giao dịch |
| --- | ---: | ---: |
| gõ sai 1 ký tự | 100.0% | 28 |
| nội dung bị cắt | 35.0% | 20 |
| quên ghi mã | 30.4% | 56 |
| đảo 2 ký tự | 100.0% | 16 |
