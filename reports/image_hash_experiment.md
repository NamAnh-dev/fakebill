# Thử nghiệm: phát hiện bill gửi lại bằng dấu vân tay ảnh

Ảnh tổng hợp cùng bố cục, chỉ khác vài con số.
Số liệu là số bit khác nhau của difference hash.

## dHash 8x8 (64 bit)

| So với | Số bit khác |
| --- | ---: |
| Cùng bill, nén JPEG 30 | 2 |
| Cùng bill, nén JPEG 60 | 3 |
| Cùng bill, nén JPEG 90 | 5 |
| Cùng bill, thu nhỏ 75% | 3 |
| Cùng bill, phóng to 180% | 3 |
| Cùng bill, cắt viền 5px | 1 |
| Bill khác, khác mã giao dịch + giờ | 1 |
| Bill khác, khác số tiền | 1 |
| Bill khác, khác tất cả | 10 |

## dHash 16x16 (256 bit)

| So với | Số bit khác |
| --- | ---: |
| Cùng bill, nén JPEG 30 | 5 |
| Cùng bill, nén JPEG 60 | 4 |
| Cùng bill, nén JPEG 90 | 7 |
| Cùng bill, thu nhỏ 75% | 6 |
| Cùng bill, phóng to 180% | 6 |
| Cùng bill, cắt viền 5px | 21 |
| Bill khác, khác mã giao dịch + giờ | 5 |
| Bill khác, khác số tiền | 3 |
| Bill khác, khác tất cả | 28 |

## dHash 32x32 (1024 bit)

| So với | Số bit khác |
| --- | ---: |
| Cùng bill, nén JPEG 30 | 20 |
| Cùng bill, nén JPEG 60 | 10 |
| Cùng bill, nén JPEG 90 | 8 |
| Cùng bill, thu nhỏ 75% | 13 |
| Cùng bill, phóng to 180% | 6 |
| Cùng bill, cắt viền 5px | 72 |
| Bill khác, khác mã giao dịch + giờ | 7 |
| Bill khác, khác số tiền | 2 |
| Bill khác, khác tất cả | 48 |

## Kết luận

Ở cả 3 cỡ, bill KHÁC số tiền lệch ít bit hơn chính bill đó sau khi nén JPEG. Ở cỡ 16 và 32,
bản cắt viền 5px của cùng bill còn lệch nhiều hơn các bill khác chỉ đổi vài con số.
Không có ngưỡng nào vừa bắt được bill gửi lại vừa không báo nhầm bill thật.
FakeBill vì vậy so **mã giao dịch** đọc trên bill (mỗi giao dịch thật chỉ có một mã).

Giới hạn: ảnh tổng hợp, 1 bố cục, font của máy chạy (số bit đổi theo font).
