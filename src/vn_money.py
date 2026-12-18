"""Đọc số tiền tiếng Việt viết bằng số ("1.250.000 VND") và bằng chữ
("Một triệu hai trăm năm mươi nghìn đồng").

Vì sao cần? Biên lai chuyển khoản thường ghi số tiền ở CẢ HAI dạng. Người sửa ảnh hay chỉ sửa
dòng chữ số (to, dễ thấy) mà quên dòng chữ. Hai dòng không khớp nhau là dấu hiệu rất mạnh.

Nguyên tắc khi đọc chữ do OCR trả về: không chắc thì trả về None ("không đọc được"),
KHÔNG đoán bừa. Đoán sai một con số sẽ làm app báo nhầm "biên lai bị sửa" và nghi oan khách thật.
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# 1. Số tiền viết bằng số
# ---------------------------------------------------------------------------

# Hoặc có dấu phân cách hàng nghìn ("1.250.000", "1,250,000.00"), hoặc một dãy số liền ("500000")
AMOUNT_PATTERN = re.compile(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?(?!\d)|\d+")


def parse_amount_digits(text: str) -> int | None:
    """Lấy số tiền đầu tiên trong chuỗi. Trả về None nếu không có số nào.

    Ví dụ:
        >>> parse_amount_digits("+1.250.000 VND")
        1250000
        >>> parse_amount_digits("1,000,000.00 VND")
        1000000
    """
    match = AMOUNT_PATTERN.search(text)
    if match is None:
        return None
    number = match.group()
    number = re.sub(r"[.,]\d{2}$", "", number) if re.search(r"[.,]\d{3}", number) else number
    return int(re.sub(r"[.,]", "", number))


# ---------------------------------------------------------------------------
# 2. Bỏ dấu tiếng Việt
# ---------------------------------------------------------------------------

def strip_accents(text: str) -> str:
    """Bỏ dấu, GIỮ NGUYÊN độ dài chuỗi (mỗi ký tự có dấu thành đúng 1 ký tự không dấu).

    Giữ nguyên độ dài để vị trí tìm được trên chuỗi không dấu dùng được cho chuỗi gốc.

    Ví dụ:
        >>> strip_accents("Bẳng chữ: Đồng")
        'Bang chu: Dong'
    """
    plain = "".join(unicodedata.normalize("NFD", ch)[0] for ch in unicodedata.normalize("NFC", text))
    return plain.replace("đ", "d").replace("Đ", "D")


# ---------------------------------------------------------------------------
# 3. Số tiền viết bằng chữ
# ---------------------------------------------------------------------------

# Từ đã BỎ DẤU. So khớp không dấu giúp chịu được lỗi OCR kiểu "trẳm", "nghin", "dông".
PLAIN_DIGITS = {
    "khong": 0, "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4,
    "nam": 5, "lam": 5, "nham": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9,
}
PLAIN_BIG_UNITS = {
    "nghin": 1_000, "ngan": 1_000, "trieu": 1_000_000, "ty": 1_000_000_000, "ti": 1_000_000_000,
}
PLAIN_OTHERS = {"muoi", "tram", "linh", "le"}
KNOWN_WORDS = set(PLAIN_DIGITS) | set(PLAIN_BIG_UNITS) | PLAIN_OTHERS

# Lỗi OCR hay gặp: đọc "i" thành "l", "1", "|"; đọc "o" thành "0". Chỉ dùng khi từ gốc không khớp.
OCR_CONFUSIONS = str.maketrans({"l": "i", "1": "i", "|": "i", "0": "o"})


def to_number_word(token: str) -> str | None:
    """Đổi một từ (có thể bị OCR đọc sai dấu) về dạng không dấu nếu nó là từ chỉ số; không thì None."""
    plain = strip_accents(token).lower()
    if plain in KNOWN_WORDS:
        return plain
    fixed = plain.translate(OCR_CONFUSIONS)      # ví dụ "trleu" -> "trieu", "hal" -> "hai"
    return fixed if fixed in KNOWN_WORDS else None


def parse_amount_words(text: str) -> int | None:
    """Đổi số tiền viết bằng chữ tiếng Việt ra số. Trả về None nếu không đọc được.

    Bước 1: lấy đoạn từ từ-chỉ-số ĐẦU TIÊN đến từ-chỉ-số CUỐI CÙNG (bỏ "Bằng chữ:" ở đầu, "đồng" ở cuối).
            Nếu giữa đoạn đó có từ lạ (OCR đọc hỏng) -> None, không đoán.
    Bước 2: đi từ trái sang phải với 3 biến
        digit : chữ số vừa đọc (ví dụ "năm" -> 5), chờ xem sau nó là "trăm", "mươi" hay hết
        group : phần dưới 1.000 đang ghép (ví dụ "hai trăm năm mươi" -> 250)
        total : phần đã chốt với nghìn / triệu / tỷ

    "mười" và "mươi" bỏ dấu đều thành "muoi". Phân biệt bằng ngữ cảnh: đứng sau chữ số 2..9
    là "mươi" (nhân 10, "hai mươi"), còn lại là "mười" (= 10, "mười lăm").

    Ví dụ:
        >>> parse_amount_words("Một triệu hai trăm năm mươi nghìn đồng")
        1250000
        >>> parse_amount_words("Bẳng chữ: Hai mươi mốt nghìn dông")
        21000
        >>> parse_amount_words("Ba mưd] sáu triệu") is None
        True
    """
    # NFC trước khi tách từ: ở dạng NFD, dấu là ký tự rời và sẽ cắt đôi từ ("na" + dấu + "m")
    tokens = re.findall(r"\w+", unicodedata.normalize("NFC", text))
    words = [to_number_word(token) for token in tokens]
    known_positions = [i for i, word in enumerate(words) if word is not None]
    if not known_positions:
        return None
    span = words[known_positions[0]:known_positions[-1] + 1]
    if None in span:
        return None

    total, group, digit = 0, 0, 0
    for word in span:
        if word in PLAIN_DIGITS:
            digit = PLAIN_DIGITS[word]
        elif word == "muoi" and digit >= 2:      # "hai mươi" = 2 x 10
            group += digit * 10
            digit = 0
        elif word == "muoi":                     # "mười" = 10 ("mười lăm" = 15)
            group += 10
        elif word == "tram":
            group += digit * 100
            digit = 0
        elif word in ("ty", "ti"):               # tỷ nhân với TẤT CẢ phần đứng trước nó
            total = (total + group + digit) * PLAIN_BIG_UNITS[word]
            group, digit = 0, 0
        elif word in PLAIN_BIG_UNITS:            # nghìn, triệu: chỉ nhân với nhóm vừa đọc
            total += (group + digit) * PLAIN_BIG_UNITS[word]
            group, digit = 0, 0
        # "linh", "lẻ": chỉ là chữ đệm, không cộng gì

    return total + group + digit


# ---------------------------------------------------------------------------
# 4. Đổi số ra chữ (dùng để tạo dữ liệu đo OCR, và để test đọc chữ theo cả hai chiều)
# ---------------------------------------------------------------------------

WORDS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
GROUP_NAMES = ["", "nghìn", "triệu", "tỷ"]


def read_three_digits(number: int, full: bool) -> list[str]:
    """Đọc một nhóm 3 chữ số (0..999).

    full=True: đọc đủ "không trăm linh..." khi có nhóm lớn hơn đứng trước ("một triệu không trăm linh năm").
    """
    hundreds, tens, units = number // 100, number // 10 % 10, number % 10
    words = []
    if full or hundreds:
        words += [WORDS[hundreds], "trăm"]
    if tens == 0 and units and (full or hundreds):
        words.append("linh")
    elif tens == 1:
        words.append("mười")
    elif tens > 1:
        words += [WORDS[tens], "mươi"]
    if units == 1 and tens > 1:
        words.append("mốt")          # hai mươi MỐT
    elif units == 5 and tens >= 1:
        words.append("lăm")          # mười LĂM, hai mươi LĂM
    elif units:
        words.append(WORDS[units])
    return words


def amount_to_words(amount: int) -> str:
    """Đổi số ra chữ tiếng Việt (ngược lại với parse_amount_words), dưới 1.000 tỷ.

    Ví dụ:
        >>> amount_to_words(1_250_000)
        'Một triệu hai trăm năm mươi nghìn đồng'
    """
    if amount == 0:
        return "Không đồng"
    groups = []                      # tách thành nhóm 3 chữ số, từ phải sang trái
    while amount:
        groups.append(amount % 1000)
        amount //= 1000

    words = []
    for index in range(len(groups) - 1, -1, -1):
        if groups[index] == 0:
            continue
        has_bigger_group = index < len(groups) - 1
        words += read_three_digits(groups[index], full=has_bigger_group)
        if GROUP_NAMES[index]:
            words.append(GROUP_NAMES[index])

    sentence = " ".join(words + ["đồng"])
    return sentence[0].upper() + sentence[1:]
