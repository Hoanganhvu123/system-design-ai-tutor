"""Layer 1: Authoritative 13-lesson Tech/IT, System Design & AI Agent curriculum.

Strict DAG rule: imports ONLY Layer 0 (states, schemas) and Python stdlib.
"""

from __future__ import annotations

import re
from typing import Any
import unicodedata

from deeptutor.agent.schemas import LessonSpec, QuizSpec

LESSONS: tuple[LessonSpec, ...] = (
    LessonSpec(
        id="napkin",
        order=1,
        module="Nền tảng",
        title="Napkin math",
        eyebrow="Bài 1 · Ước lượng trước khi vẽ",
        lead="Senior không vẽ hộp trước. Họ tính QPS, dung lượng và băng thông trong hai phút, rồi để con số quyết định kiến trúc.",
        demo="napkin",
        demo_title="Máy tính ước lượng",
        body_html=(
            "<h2>Ba con số phải ra được ngay</h2>"
            "<ul>"
            "<li><strong>QPS trung bình</strong> = DAU × request mỗi người ÷ 86 400. Làm tròn 1 ngày ≈ 10<sup>5</sup> giây cho nhanh.</li>"
            "<li><strong>QPS đỉnh</strong> ≈ 2–3 lần trung bình. Thiết kế cho đỉnh, không cho trung bình.</li>"
            "<li><strong>Dung lượng</strong> = số bản ghi ghi mỗi ngày × kích thước × 365 × số bản sao.</li>"
            "</ul>"
            "<h2>Ngưỡng để đổi kiến trúc</h2>"
            "<ul>"
            "<li>Dưới ~1 000 QPS: một Postgres tốt + cache là đủ.</li>"
            "<li>~10 000 QPS đọc: read replica, CDN, cache phía trước.</li>"
            "<li>Ghi vượt khả năng một node hoặc dữ liệu vượt vài TB: tính đến sharding.</li>"
            "</ul>"
            "<p>Câu nói của senior trong phỏng vấn: “Tôi ước lượng trước để biết mình có cần phân tán hay không.”</p>"
        ),
        key_takeaways=[
            "QPS trung bình = DAU * req_per_day / 86400; QPS đỉnh ~ 2-3x trung bình.",
            "Dưới 1 000 QPS: 1 Postgres + cache; ~10 000 QPS đọc: cache + CDN + read replica; ghi lớn / vài TB: shard.",
        ],
        quiz=QuizSpec(
            question="10 triệu DAU, mỗi người 20 request/ngày. QPS trung bình gần nhất?",
            options=["~230", "~2 300", "~23 000", "~230 000"],
            answer_index=1,
            explanation="10^7 × 20 = 2×10^8 request/ngày; chia ~86 400 giây ≈ 2 300 QPS. Đỉnh khoảng 5 000–7 000.",
        ),
        chips=[
            "Ước lượng hệ thống giống Twitter",
            "Vì sao thiết kế cho QPS đỉnh?",
            "Cho tôi 3 bài tập napkin math",
        ],
        skills=["system_design", "capacity_estimation"],
    ),
    LessonSpec(
        id="latency",
        order=2,
        module="Nền tảng",
        title="Độ trễ cần thuộc",
        eyebrow="Bài 2 · Cảm giác về tốc độ",
        lead="Mỗi tầng xa hơn CPU chậm hơn khoảng một bậc độ lớn. Thuộc bảng này thì biết ngay nên cache ở đâu.",
        demo="latency",
        demo_title="Thang độ trễ (thang log)",
        body_html=(
            "<h2>Quy tắc rút ra</h2>"
            "<ul>"
            "<li>RAM nhanh hơn SSD khoảng 100 lần, SSD nhanh hơn mạng xuyên lục địa khoảng 1 000 lần.</li>"
            "<li>Một round-trip giữa hai vùng tốn hơn 100 ms: gộp request, đặt dữ liệu gần người dùng.</li>"
            "<li>Trong một data center, gọi mạng ~0,5 ms: 20 lời gọi nối tiếp đã là 10 ms. Gọi song song khi có thể.</li>"
            "</ul>"
            "<p>Số liệu là bậc độ lớn, khoảng — phần cứng thực tế khác nhau.</p>"
        ),
        key_takeaways=[
            "L1 ~1 ns, RAM ~100 ns, SSD random ~100 us, DC RTT ~0.5 ms, SSD 1MB seq ~1 ms, HDD seek ~10 ms, VN-US RTT ~200 ms.",
            "Gọi nối tiếp nhân độ trễ; gộp request, gọi song song và đưa dữ liệu gần user.",
        ],
        quiz=QuizSpec(
            question="API gọi 6 service nối tiếp trong cùng data center, mỗi service đọc SSD một lần. Độ trễ ước chừng?",
            options=["~0,1 ms", "~1–5 ms", "~100 ms", "~1 s"],
            answer_index=1,
            explanation="6 × (0,5 ms mạng + ~0,1–0,2 ms SSD) ≈ 4 ms. Chưa tính thời gian xử lý.",
        ),
        chips=[
            "Vì sao đọc tuần tự nhanh hơn đọc ngẫu nhiên?",
            "Khi nào nên dùng CDN?",
            "Giải thích tail latency p99",
        ],
        skills=["system_design", "performance"],
    ),
    LessonSpec(
        id="journey",
        order=3,
        module="Scale 1 → 10 triệu user",
        title="Từ 1 tới 10 triệu user",
        eyebrow="Bài 3 · Hành trình mở rộng",
        lead="Không ai thiết kế cho 10 triệu user từ ngày đầu. Mỗi bậc ×10 user làm lộ ra đúng một nút thắt; kiến trúc lớn lên bằng cách gỡ từng nút thắt đó.",
        demo="journey",
        demo_title="Kiến trúc theo số user",
        body_html=(
            "<h2>Sáu bậc, sáu nút thắt</h2>"
            "<ul>"
            "<li><strong>1 user</strong>: một máy chạy cả web và DB. Nút thắt: hai thứ tranh tài nguyên, chết là chết hết.</li>"
            "<li><strong>1 k</strong>: tách DB ra máy riêng, có DNS. Nút thắt: một web server là điểm chết duy nhất.</li>"
            "<li><strong>10 k</strong>: load balancer + nhiều web server <em>stateless</em>, session đẩy ra Redis. Nút thắt: DB đọc quá tải.</li>"
            "<li><strong>100 k</strong>: cache cho dữ liệu nóng, CDN cho file tĩnh, read replica. Nút thắt: việc chậm (gửi mail, xử lý ảnh) chặn request.</li>"
            "<li><strong>1 M</strong>: hàng đợi + worker, autoscale, monitoring và alert. Nút thắt: ghi vượt một DB primary, dữ liệu lên TB.</li>"
            "<li><strong>10 M</strong>: shard DB theo <code>user_id</code>, nhiều region, tách service theo domain. Nút thắt mới là con người: vận hành, on-call, chi phí.</li>"
            "</ul>"
            "<h2>Cách senior trả lời trong phỏng vấn</h2>"
            "<ul>"
            "<li>Bắt đầu từ kiến trúc đơn giản nhất chạy được, nói rõ giới hạn của nó.</li>"
            "<li>Dùng napkin math để chỉ ra nút thắt ở bậc kế tiếp, rồi mới thêm thành phần.</li>"
            "<li>Mỗi thành phần thêm vào đều có giá: độ trễ, nhất quán, chi phí, độ phức tạp. Nói ra cái giá đó.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Tiến hóa theo nút thắt: 1 -> 1k (tách DB) -> 10k (LB + stateless) -> 100k (Cache/CDN/Replica) -> 1M (Queue/Worker) -> 10M (Shard/Multi-region).",
            "Luôn nêu trade-off (độ trễ, nhất quán, chi phí, vận hành) khi thêm thành phần mới.",
        ],
        quiz=QuizSpec(
            question="Hệ thống 100 k user, DB primary CPU 90% và 85% truy vấn là đọc. Bước hợp lý tiếp theo?",
            options=[
                "Shard DB ngay",
                "Thêm cache + read replica",
                "Chuyển sang microservices",
                "Mua máy DB gấp đôi rồi thôi",
            ],
            answer_index=1,
            explanation="Tải chủ yếu là đọc nên cache và replica gỡ đúng nút thắt, rẻ và nhanh. Shard để dành khi ghi hoặc dữ liệu vượt một máy.",
        ),
        chips=[
            "Vì sao web server phải stateless?",
            "Khi nào mới cần shard?",
            "Thiết kế lại Instagram từ 1 tới 10 triệu user",
        ],
        skills=["system_design", "distributed_systems"],
    ),
    LessonSpec(
        id="queue",
        order=4,
        module="Scale 1 → 10 triệu user",
        title="Hàng đợi và xử lý nền",
        eyebrow="Bài 4 · Tách việc chậm khỏi request",
        lead="Hàng đợi hấp thụ đỉnh tải và tách việc chậm ra khỏi request. Nhưng nếu tốc độ đẩy vào lớn hơn tốc độ xử lý, backlog sẽ tăng mãi.",
        demo="queue",
        demo_title="Backlog của hàng đợi trong 60 giây",
        body_html=(
            "<h2>Khi nào cần hàng đợi</h2>"
            "<ul>"
            "<li>Việc không cần trả kết quả ngay: gửi email, resize ảnh, tính feed, ghi log phân tích.</li>"
            "<li>Tải có đỉnh nhọn: hàng đợi san phẳng, worker xử lý theo tốc độ ổn định.</li>"
            "<li>Nối các service mà không bắt chúng sống cùng lúc.</li>"
            "</ul>"
            "<h2>Quy tắc vàng</h2>"
            "<ul>"
            "<li>Về lâu dài, tốc độ xử lý phải lớn hơn tốc độ đẩy vào. Hàng đợi chỉ mua thời gian, không tạo thêm sức xử lý.</li>"
            "<li>Theo dõi <strong>độ dài backlog</strong> và <strong>tuổi message cũ nhất</strong>; autoscale worker theo hai số này.</li>"
            "<li>Xử lý phải <strong>idempotent</strong>: hầu hết hàng đợi giao <em>ít nhất một lần</em>, message có thể đến hai lần.</li>"
            "<li>Message lỗi nhiều lần đưa vào dead-letter queue, đừng để nó chặn cả hàng.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Điều kiện ổn định: tổng tốc độ worker > tốc độ producer dài hạn (thường dư 20-30% để tiêu backlog).",
            "Bắt buộc idempotency và dead-letter queue (DLQ) vì at-least-once delivery.",
        ],
        quiz=QuizSpec(
            question="Producer đẩy 300 msg/s ổn định, mỗi worker xử lý 25 msg/s. Cần tối thiểu bao nhiêu worker để backlog không tăng?",
            options=["10", "12", "13", "25"],
            answer_index=2,
            explanation="300 ÷ 25 = 12 là vừa khít, không còn dư để tiêu backlog sau đỉnh. Cần ít nhất 13, thực tế để thêm 20–30% dự phòng.",
        ),
        chips=[
            "Kafka khác RabbitMQ thế nào?",
            "Exactly-once có thật không?",
            "Thiết kế hệ thống gửi 1 triệu email",
        ],
        skills=["system_design", "distributed_systems"],
    ),
    LessonSpec(
        id="limiter",
        order=5,
        module="Scale 1 → 10 triệu user",
        title="Rate limiter",
        eyebrow="Bài 5 · Bảo vệ hệ thống khỏi chính user",
        lead="Rate limiter quyết định request nào được vào khi tải vượt sức. Token bucket cho phép burst ngắn nhưng giữ tốc độ trung bình.",
        demo="limiter",
        demo_title="Token bucket qua 12 giây",
        body_html=(
            "<h2>Các thuật toán</h2>"
            "<ul>"
            "<li><strong>Token bucket</strong>: xô chứa tối đa B token, nạp r token mỗi giây; mỗi request lấy một token. Cho burst tới B, trung bình không vượt r.</li>"
            "<li><strong>Leaky bucket</strong>: xả đều với tốc độ cố định, làm mượt tuyệt đối, không cho burst.</li>"
            "<li><strong>Fixed window</strong>: đếm theo từng phút. Đơn giản nhưng lọt gấp đôi ở ranh giới hai cửa sổ.</li>"
            "<li><strong>Sliding window</strong>: chính xác hơn, tốn bộ nhớ hơn.</li>"
            "</ul>"
            "<h2>Trong hệ phân tán</h2>"
            "<ul>"
            "<li>Bộ đếm đặt ở Redis với thao tác nguyên tử (Lua script hoặc <code>INCR</code> + TTL).</li>"
            "<li>Trả <code>429 Too Many Requests</code> kèm header <code>Retry-After</code>.</li>"
            "<li>Giới hạn theo nhiều khóa: user, IP, API key, endpoint đắt.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Token bucket cho phép burst tới B và giữ trung bình <= r; Redis Lua script đảm bảo atomic trong hệ phân tán.",
            "Trả 429 kèm Retry-After và limit theo nhiều chiều (user, API key, token LLM).",
        ],
        quiz=QuizSpec(
            question="Token bucket B = 20, r = 5/s, xô đang đầy. Client bắn 30 request trong cùng một giây. Bao nhiêu request qua?",
            options=["5", "20", "25", "30"],
            answer_index=1,
            explanation="Xô đầy có 20 token nên 20 request qua ngay; token nạp lại rải đều trong giây, nên trong khoảnh khắc burst gần như chỉ có 20.",
        ),
        chips=[
            "Rate limit phân tán bằng Redis",
            "Token bucket khác leaky bucket ra sao?",
            "Rate limit cho API LLM tính theo token",
        ],
        skills=["system_design", "distributed_systems"],
    ),
    LessonSpec(
        id="replica",
        order=6,
        module="Scale 1 → 10 triệu user",
        title="Replication và nhất quán",
        eyebrow="Bài 6 · Nhanh, đúng, sống sót: chọn hai",
        lead="Sao chép dữ liệu cho phép đọc nhiều hơn và sống sót khi máy chết. Đổi lại phải chọn: chờ bao nhiêu bản sao xác nhận trước khi trả lời ghi.",
        demo="replica",
        demo_title="Ghi một bản ghi qua N bản sao",
        body_html=(
            "<h2>Ba chế độ</h2>"
            "<ul>"
            "<li><strong>Async</strong>: leader ghi xong là trả lời, bản sao đuổi theo sau. Ghi nhanh nhất; leader chết có thể mất dữ liệu vừa ghi.</li>"
            "<li><strong>Sync</strong>: chờ mọi bản sao xác nhận. Không mất dữ liệu, nhưng ghi chậm bằng bản sao chậm nhất.</li>"
            "<li><strong>Quorum</strong>: chờ W trong N bản, đọc R bản. Nếu R + W &gt; N thì mỗi lần đọc chạm ít nhất một bản mới nhất.</li>"
            "</ul>"
            "<h2>CAP nói gì thật sự</h2>"
            "<p>Khi mạng bị chia cắt, bạn chọn giữa trả lời (có thể cũ) và từ chối để giữ đúng. Lúc mạng bình thường, đánh đổi thực tế là <strong>độ trễ với nhất quán</strong> (PACELC).</p>"
        ),
        key_takeaways=[
            "Quorum strong read: R + W > N. Chịu lỗi ghi khi chết tối đa N - W bản sao.",
            "PACELC: khi có partition chọn A/C; khi bình thường chọn Latency/Consistency.",
        ],
        quiz=QuizSpec(
            question="N = 5 bản sao, W = 3. Cần R tối thiểu bao nhiêu để đọc luôn thấy bản ghi mới nhất?",
            options=["1", "2", "3", "5"],
            answer_index=2,
            explanation="Cần R + W > N, tức R > 2, nên R = 3. Khi đó tập đọc và tập ghi luôn giao nhau ít nhất một bản.",
        ),
        chips=[
            "Giải thích CAP và PACELC",
            "Leader chết thì failover thế nào?",
            "Read-your-writes làm sao cho đúng?",
        ],
        skills=["system_design", "databases", "distributed_systems"],
    ),
    LessonSpec(
        id="lb",
        order=7,
        module="Mở rộng",
        title="Load balancer",
        eyebrow="Bài 7 · Chia tải",
        lead="Load balancer biến nhiều máy thành một địa chỉ. Thuật toán chia tải quyết định máy nào bị quá tải khi request không đều nhau.",
        demo="lb",
        demo_title="Mô phỏng chia tải",
        body_html=(
            "<h2>Thuật toán phổ biến</h2>"
            "<ul>"
            "<li><strong>Round robin</strong>: lần lượt từng máy. Đơn giản, nhưng tệ khi request nặng nhẹ khác nhau.</li>"
            "<li><strong>Least connections</strong>: gửi tới máy đang bận ít nhất. Tốt cho request dài như websocket, LLM stream.</li>"
            "<li><strong>Ngẫu nhiên hai lựa chọn</strong>: bốc hai máy, chọn máy nhẹ hơn. Gần bằng least-conn mà không cần trạng thái toàn cục.</li>"
            "</ul>"
            "<h2>L4 hay L7</h2>"
            "<p>L4 chia theo TCP, nhanh và rẻ. L7 đọc HTTP nên định tuyến theo path, header, cookie; cần cho canary và A/B.</p>"
            "<h2>Điểm senior hay hỏi</h2>"
            "<ul>"
            "<li>Health check và rút máy hỏng ra khỏi pool.</li>"
            "<li>Sticky session là nợ: hãy để server stateless, đẩy session ra Redis.</li>"
            "<li>Bản thân LB cũng cần dự phòng (cặp active-passive, DNS, anycast).</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Request dài (WebSocket, LLM streaming) ưu tiên Least Connections hoặc Power-of-Two Choices thay vì Round Robin.",
            "L4 cho throughput TCP thuần; L7 cho routing HTTP, canary, TLS termination.",
        ],
        quiz=QuizSpec(
            question="Dịch vụ chat LLM stream mỗi request 5–60 giây. Thuật toán nào hợp nhất?",
            options=["Round robin", "Least connections", "Hash theo IP", "Ngẫu nhiên"],
            answer_index=1,
            explanation="Thời gian request chênh lệch lớn, nên chia theo số kết nối đang mở để tránh dồn vào một máy.",
        ),
        chips=[
            "L4 và L7 khác nhau thế nào?",
            "Thiết kế LB cho websocket",
            "Consistent hashing dùng trong LB ra sao?",
        ],
        skills=["system_design", "networking"],
    ),
    LessonSpec(
        id="cache",
        order=8,
        module="Mở rộng",
        title="Caching",
        eyebrow="Bài 8 · Đọc nhanh, ghi đúng",
        lead="Cache là đòn bẩy rẻ nhất. Tỷ lệ hit chỉ tăng từ 90% lên 99% là tải DB giảm 10 lần.",
        demo="cache",
        demo_title="Hit ratio và tải database",
        body_html=(
            "<h2>Các chiến lược</h2>"
            "<ul>"
            "<li><strong>Cache-aside</strong>: app đọc cache, miss thì đọc DB rồi ghi cache. Mặc định cho hầu hết hệ thống.</li>"
            "<li><strong>Write-through</strong>: ghi cả cache và DB cùng lúc. Đọc luôn tươi, ghi chậm hơn.</li>"
            "<li><strong>Write-back</strong>: ghi cache trước, DB sau. Nhanh nhất, có rủi ro mất dữ liệu.</li>"
            "</ul>"
            "<h2>Ba lỗi kinh điển</h2>"
            "<ul>"
            "<li><strong>Thundering herd</strong>: key nóng hết hạn, nghìn request cùng đập vào DB. Sửa bằng khóa một người nạp lại, hoặc làm mới trước khi hết hạn.</li>"
            "<li><strong>Dữ liệu cũ</strong>: chọn TTL theo mức chịu đựng của nghiệp vụ; xóa key khi ghi.</li>"
            "<li><strong>Cache penetration</strong>: truy vấn key không tồn tại liên tục. Cache cả kết quả rỗng, hoặc dùng bloom filter.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "DB QPS = Read QPS * (1 - hit_ratio). Tăng hit 90% -> 99% giảm 10x tải DB.",
            "3 bẫy cache: Thundering herd (singleflight/lock), Stale data (TTL + invalidate), Penetration (bloom filter / null cache).",
        ],
        quiz=QuizSpec(
            question="Hệ thống 10 000 QPS đọc, hit ratio 95%. DB nhận bao nhiêu QPS?",
            options=["50", "500", "5 000", "9 500"],
            answer_index=1,
            explanation="Miss 5% × 10 000 = 500 QPS xuống DB.",
        ),
        chips=[
            "Cache-aside khác write-through ra sao?",
            "Xử lý thundering herd thế nào?",
            "Redis hay Memcached?",
        ],
        skills=["system_design", "caching"],
    ),
    LessonSpec(
        id="shard",
        order=9,
        module="Mở rộng",
        title="Sharding và consistent hashing",
        eyebrow="Bài 9 · Chia dữ liệu",
        lead="Khi một máy không chứa nổi dữ liệu, ta chia ra. Cách chia quyết định bao nhiêu dữ liệu phải di chuyển mỗi lần thêm máy.",
        demo="hash",
        demo_title="Vòng băm",
        body_html=(
            "<h2>Vì sao không dùng key % N</h2>"
            "<p>Đổi N từ 4 lên 5 thì khoảng 80% key đổi chỗ. Cache lạnh hàng loạt, DB phải chuyển gần hết dữ liệu.</p>"
            "<h2>Consistent hashing</h2>"
            "<ul>"
            "<li>Đặt máy và key lên cùng một vòng tròn băm; key thuộc về máy đầu tiên theo chiều kim đồng hồ.</li>"
            "<li>Thêm một máy chỉ lấy key của một đoạn: trung bình 1/N dữ liệu di chuyển.</li>"
            "<li><strong>Virtual node</strong>: mỗi máy chiếm nhiều điểm trên vòng để tải đều hơn.</li>"
            "</ul>"
            "<h2>Chọn shard key</h2>"
            "<p>Key tốt phân bố đều và đi kèm truy vấn chính (<code>user_id</code> cho mạng xã hội). Key tồi tạo hot shard (ngày tạo, quốc gia).</p>"
        ),
        key_takeaways=[
            "Consistent hashing chỉ di chuyển ~1/(N+1) key khi thêm node thứ N+1; virtual nodes giảm lệch tải.",
            "Shard key phải có cardinality cao, phân bố đều và khớp truy vấn chính.",
        ],
        quiz=QuizSpec(
            question="Có 10 node dùng consistent hashing, thêm node thứ 11. Khoảng bao nhiêu key phải di chuyển?",
            options=["~1/11", "~1/2", "~10/11", "Toàn bộ"],
            answer_index=0,
            explanation="Node mới chỉ nhận một phần vòng, trung bình 1/(N+1) số key.",
        ),
        chips=[
            "Chọn shard key cho app chat",
            "Virtual node giải quyết gì?",
            "Resharding không downtime thế nào?",
        ],
        skills=["system_design", "databases", "distributed_systems"],
    ),
    LessonSpec(
        id="loop",
        order=10,
        module="Kiến trúc agent",
        title="Vòng lặp agent",
        eyebrow="Bài 10 · Suy nghĩ, hành động, quan sát",
        lead="Agent là một vòng lặp: LLM chọn công cụ, hệ thống chạy công cụ, kết quả quay lại LLM cho tới khi đủ để trả lời.",
        demo="loop",
        demo_title="Một lượt agent, từng bước",
        body_html=(
            "<h2>Các thành phần</h2>"
            "<ul>"
            "<li><strong>Context</strong>: system prompt, lịch sử, kết quả công cụ. Đây là “bộ nhớ làm việc”, có giới hạn token.</li>"
            "<li><strong>Tool</strong>: hàm có schema rõ ràng. Mô tả tool là một phần của prompt.</li>"
            "<li><strong>Điều kiện dừng</strong>: model trả lời không gọi tool, hoặc chạm giới hạn bước, thời gian, chi phí.</li>"
            "</ul>"
            "<h2>Bài toán của senior</h2>"
            "<ul>"
            "<li>Giới hạn số vòng và ngân sách token mỗi lượt.</li>"
            "<li>Tool lỗi thì trả lỗi có cấu trúc cho model tự sửa, không ném exception làm vỡ lượt.</li>"
            "<li>Stream sự kiện (đang gọi tool, kết quả) ra giao diện để người dùng thấy tiến trình.</li>"
            "<li>Lưu bền từng sự kiện để phát lại khi mất kết nối.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Tool thất bại phải trả ToolEnvelope có cấu trúc ({ok: false, error}) để model tự xử lý, không crash lượt.",
            "Luôn đặt max_rounds, token budget, và persist/replay stream events.",
        ],
        quiz=QuizSpec(
            question="Agent gọi web_search, API trả 500. Cách xử lý tốt nhất?",
            options=[
                "Ném exception, kết thúc lượt",
                "Trả kết quả lỗi có cấu trúc cho model",
                "Thử lại vô hạn",
                "Bỏ qua và trả lời luôn",
            ],
            answer_index=1,
            explanation="Model đọc được lỗi để thử cách khác hoặc báo người dùng; lượt không bị vỡ. Kèm giới hạn số lần thử.",
        ),
        chips=[
            "ReAct là gì?",
            "Khi nào agent nên dừng?",
            "Quản lý context window dài thế nào?",
        ],
        skills=["ai_agents", "langgraph"],
    ),
    LessonSpec(
        id="layers",
        order=11,
        module="Kiến trúc agent",
        title="Tool và Capability (LangGraph 5-Layer DAG)",
        eyebrow="Bài 11 · Mô hình hai tầng + 5-Layer DAG",
        lead="Một kiến trúc gọn: tool là hàm một phát do LLM chọn; capability là pipeline nhiều giai đoạn tiếp quản cả lượt, được điều phối qua LangGraph StateGraph theo 5 tầng DAG nghiêm ngặt.",
        demo="layers",
        demo_title="Kiến trúc DeepTutor + LangGraph 5-Layer DAG",
        body_html=(
            "<h2>Vì sao tách hai tầng và 5-layer DAG</h2>"
            "<ul>"
            "<li><strong>Tool</strong> nhỏ, không trạng thái, dễ test, chạy qua Read-Pool / Write-Barrier với ToolEnvelope thống nhất.</li>"
            "<li><strong>Capability</strong> có giai đoạn riêng, prompt riêng, đầu ra riêng: deep_research, deep_question, visualize, system_design_tutor.</li>"
            "<li><strong>LangGraph 5-Layer DAG</strong>: Layer 0 (states/schemas) → Layer 1 (curriculum/grounding) → Layer 2 (tools/events/prompts/memory/skills) → Layer 3 (nodes) → Layer 4 (graph/routes/factory).</li>"
            "</ul>"
            "<h2>Hợp đồng chung</h2>"
            "<p>Mọi lối vào (CLI, WebSocket, SDK, REST/SSE) đi qua cùng một dịch vụ lượt và LangGraph <code>StateGraph</code>; mỗi lượt kết thúc bằng cùng một phong bì kết quả và đi qua quality gate.</p>"
        ),
        key_takeaways=[
            "Tool = stateless single-shot function; Capability = multi-stage stateful workflow.",
            "5-Layer DAG ngăn circular imports và được kiểm chứng tự động bằng AST tests.",
        ],
        quiz=QuizSpec(
            question="Muốn thêm tính năng “sinh đề thi 4 bước có review”. Nên làm thành gì?",
            options=[
                "Một tool",
                "Một capability",
                "Sửa system prompt",
                "Một endpoint REST riêng",
            ],
            answer_index=1,
            explanation="Nhiều giai đoạn, có trạng thái và đầu ra riêng: đúng vai capability. Bên trong vẫn có thể gọi tool.",
        ),
        chips=[
            "Thiết kế registry cho plugin",
            "LangGraph StateGraph và StreamBus phối hợp thế nào?",
            "Khi nào tool nên thành capability?",
        ],
        skills=["ai_agents", "langgraph", "architecture"],
    ),
    LessonSpec(
        id="rag",
        order=12,
        module="Kiến trúc agent",
        title="RAG pipeline",
        eyebrow="Bài 12 · Trả lời bằng tài liệu",
        lead="RAG đưa đúng đoạn tài liệu vào context trước khi model trả lời. Chất lượng phụ thuộc vào chunking và retrieval nhiều hơn vào model.",
        demo="rag",
        demo_title="Pipeline RAG",
        body_html=(
            "<h2>Hai pha</h2>"
            "<ul>"
            "<li><strong>Nạp</strong> (offline): tách văn bản, chia chunk, tạo embedding, lưu vào chỉ mục.</li>"
            "<li><strong>Truy vấn</strong> (online): embed câu hỏi, lấy top-k, rerank, ghép vào prompt, sinh câu trả lời kèm trích dẫn.</li>"
            "</ul>"
            "<h2>Đòn bẩy chất lượng</h2>"
            "<ul>"
            "<li>Hybrid search: BM25 + vector bắt cả từ khóa hiếm lẫn ngữ nghĩa.</li>"
            "<li>Rerank bằng cross-encoder trên top 50 rồi giữ top 5.</li>"
            "<li>Đo bằng tập câu hỏi có đáp án: recall@k cho retrieval, độ trung thực cho câu trả lời.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Hybrid search (BM25 + vector) + cross-encoder rerank là đòn bẩy mạnh nhất cho RAG.",
            "Đo riêng retrieval (recall@k) và generation (faithfulness/groundedness).",
        ],
        quiz=QuizSpec(
            question="Người dùng hỏi mã lỗi “E-4092” nhưng RAG trả đoạn không liên quan. Sửa trước tiên?",
            options=[
                "Đổi model lớn hơn",
                "Thêm BM25 (hybrid search)",
                "Tăng temperature",
                "Tăng chunk lên 8 000 token",
            ],
            answer_index=1,
            explanation="Mã định danh hiếm khó bắt bằng embedding; tìm theo từ khóa xử lý tốt.",
        ),
        chips=[
            "Chọn chunk size thế nào?",
            "Đánh giá RAG ra sao?",
            "GraphRAG khác RAG thường gì?",
        ],
        skills=["ai_agents", "rag_engineering"],
    ),
    LessonSpec(
        id="multi",
        order=13,
        module="Kiến trúc agent",
        title="Điều phối nhiều agent",
        eyebrow="Bài 13 · Orchestrator và worker",
        lead="Nhiều agent chỉ đáng khi việc tách được thành phần độc lập. So sánh thời gian và chi phí của ba mẫu điều phối.",
        demo="multi",
        demo_title="So sánh mẫu điều phối",
        body_html=(
            "<h2>Ba mẫu</h2>"
            "<ul>"
            "<li><strong>Tuần tự</strong>: đầu ra bước trước là đầu vào bước sau. Dễ debug, chậm.</li>"
            "<li><strong>Song song</strong>: orchestrator chia việc độc lập, gộp kết quả. Nhanh, tốn token gấp nhiều lần.</li>"
            "<li><strong>Phân cấp</strong>: orchestrator giao cho trưởng nhóm, trưởng nhóm giao tiếp. Cho việc rất lớn.</li>"
            "</ul>"
            "<h2>Cái giá</h2>"
            "<ul>"
            "<li>Mỗi worker khởi động lạnh, phải nhận lại context: bản giao việc phải tự đủ.</li>"
            "<li>Lỗi lan: một worker sai khiến bản gộp sai. Cần bước kiểm tra.</li>"
            "<li>Quy tắc: bắt đầu bằng một agent, tách khi đo thấy nghẽn.</li>"
            "</ul>"
        ),
        key_takeaways=[
            "Bắt đầu với 1 agent; chỉ tách song song khi các tác vụ độc lập và đo thấy nghẽn latency.",
            "Cần bước kiểm tra/gate trước khi gộp để chống lỗi lan truyền.",
        ],
        quiz=QuizSpec(
            question="Cần tóm tắt 40 file độc lập rồi viết báo cáo chung. Mẫu nào?",
            options=[
                "Một agent tuần tự",
                "Song song rồi gộp",
                "Phân cấp 3 tầng",
                "Không dùng agent",
            ],
            answer_index=1,
            explanation="Các file độc lập nên chạy song song, rồi một bước gộp viết báo cáo.",
        ),
        chips=[
            "Khi nào KHÔNG nên dùng multi-agent?",
            "Thiết kế bản giao việc cho worker",
            "Chống lỗi lan giữa các agent",
        ],
        skills=["ai_agents", "langgraph", "orchestration"],
    ),
)

LESSON_MAP: dict[str, LessonSpec] = {lesson.id: lesson for lesson in LESSONS}


def _fold(text: str) -> str:
    folded = (text or "").lower().replace("đ", "d")
    normalized = unicodedata.normalize("NFKD", folded)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def _contains_token(folded_text: str, token: str) -> bool:
    """Match whole token/phrase boundaries so short IDs like 'lb' or 'rag' never false-match."""
    if not token:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", folded_text) is not None


def list_lessons() -> list[LessonSpec]:
    """Return all 13 lessons in canonical curriculum order."""
    return list(LESSONS)


def list_modules() -> list[dict[str, Any]]:
    """Group lessons by curriculum module preserving order."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for lesson in LESSONS:
        grouped.setdefault(lesson.module, []).append(lesson.model_dump())
    return [{"module": mod, "lessons": items} for mod, items in grouped.items()]


def get_lesson(lesson_id: str) -> LessonSpec | None:
    """Resolve a lesson by exact id (case-insensitive)."""
    if not lesson_id:
        return None
    return LESSON_MAP.get(lesson_id.strip().lower())


def find_lesson_by_query(query: str) -> LessonSpec | None:
    """Best-effort deterministic match from Vietnamese/English query text to a lesson."""
    folded = _fold(query or "")
    if not folded:
        return None

    # Exact id or title match first (word-boundary guarded for short ids like 'lb' / 'rag')
    for lesson in LESSONS:
        if _contains_token(folded, lesson.id) or _fold(lesson.title) in folded:
            return lesson

    keyword_map: dict[str, tuple[str, ...]] = {
        "napkin": ("napkin", "qps", "dau", "uoc luong", "capacity", "bang thong"),
        "latency": ("latency", "do tre", "p99", "ssd", "ram", "rtt"),
        "journey": ("10 trieu", "10m", "hanh trinh", "scale", "stateless"),
        "queue": ("queue", "hang doi", "kafka", "rabbitmq", "backlog", "worker", "dlq"),
        "limiter": ("rate limit", "token bucket", "leaky bucket", "429"),
        "replica": ("replica", "quorum", "cap", "pacelc", "nhat quan", "leader"),
        "lb": ("load balancer", "load balancing", "chia tai", "round robin", "least conn", "l4", "l7"),
        "cache": ("cache", "caching", "redis", "memcached", "hit ratio", "thundering herd"),
        "shard": ("shard", "sharding", "consistent hash", "vong bam", "virtual node"),
        "loop": ("vong lap agent", "agent loop", "react", "tool call"),
        "layers": ("capability", "langgraph", "5-layer", "streambus", "hai tang"),
        "rag": ("rag", "chunk", "bm25", "rerank", "embedding", "graphrag"),
        "multi": ("multi-agent", "nhieu agent", "dieu phoi", "orchestrator", "song song", "phan cap"),
    }
    for lesson_id, keywords in keyword_map.items():
        if any(_contains_token(folded, kw) for kw in keywords):
            return LESSON_MAP[lesson_id]
    return None
