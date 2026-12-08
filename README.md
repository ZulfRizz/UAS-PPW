# SLR Citation &amp; Web PageRank

Aplikasi Flask multi-halaman untuk Tugas Praktikum Pemrograman Web (Universitas Trunojoyo Madura).

| Halaman | Isi |
|---|---|
| **1. Sitasi &amp; Ko-sitasi** (`/`) | Hasil crawling paper (kueri Scopus/WoS/ScienceDirect sendiri): ekstraksi daftar referensi tiap jurnal dari OpenAlex, graf sitasi paper→paper, pasangan ko-sitasi, dan peringkat **jurnal dengan ko-sitasi tertinggi**. |
| **2. Web Crawling &amp; PageRank** (`/pagerank/`) | Port dari `website-pagerank`: crawler BFS domain `trunojoyo.ac.id` (maks. 150 halaman, depth 3, delay 1 s, hormati robots.txt) + PageRank α = 0.85. |

Data halaman 1 sudah **diprakomputasi** ke `data/derived/`, jadi aplikasi tidak memanggil OpenAlex saat runtime.

---

## Struktur folder

```
slr-pagerank/
├── Dockerfile               # image tunggal (2 halaman)
├── docker-compose.yml       # port host 9034 -> container 5000
├── requirements.txt
├── .env.example
├── wsgi.py                  # entry point (gunicorn / flask)
├── config.py                # konfigurasi crawl + SLR + OpenAlex
├── app/
│   ├── __init__.py          # create_app(), filter Jinja, /health
│   ├── jobs.py              # background job crawler (in-memory)
│   └── routes/
│       ├── slr.py           # halaman 1
│       └── pagerank.py      # halaman 2
├── slr/
│   ├── references.py        # ekstraksi referenced_works via OpenAlex + cache
│   ├── graph.py             # graf sitasi, ko-sitasi, PageRank
│   └── loader.py            # pembaca data/derived (read-only)
├── crawler/                 # crawler BFS (dari website-pagerank)
├── analysis/                # PageRank + metrik graf
├── services/crawl_service.py# orkestrasi crawl -> graf -> ranking
├── utils/validators.py      # validasi seed, anti-SSRF
├── visualization/           # chart halaman 1 & 2 (matplotlib Agg)
├── scripts/build_dataset.py # CLI pembangun dataset halaman 1
├── data/
│   ├── raw/                 # papers.csv, kueri_dipakai.json, log_pencarian.csv
│   ├── derived/             # hasil build (dipakai halaman 1)
│   ├── cache/openalex/      # cache respons OpenAlex
│   └── outputs/             # hasil crawl halaman 2
├── templates/               # base, index, papers, paper, method, pagerank, error
├── static/{css,js}
└── tests/                   # pytest: graf ko-sitasi + smoke test Flask
```

---

## Menjalankan lokal (tanpa Docker)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 1) bangun dataset halaman 1 (butuh internet sekali; hasil di-cache)
python scripts/build_dataset.py

# 2) jalankan
python wsgi.py                   # http://localhost:5000
```

Uji cepat tanpa internet penuh:

```bash
python scripts/build_dataset.py --limit 5     # 5 paper pertama
python scripts/build_dataset.py --no-cache    # ambil ulang dari OpenAlex
pytest -q
```

Jika `data/derived/` belum ada, halaman 1 tetap terbuka dan menampilkan instruksi build.

---

## Docker

### 1. Build image

```bash
docker build -t slr-pagerank:latest .
# lewati build dataset (pakai CSV yang sudah ada di repo):
docker build --build-arg BUILD_DATASET=0 -t slr-pagerank:latest .
```

Saat build, `scripts/build_dataset.py --allow-fail` dijalankan di dalam image: hasil nyata 116 paper, 2.786 referensi, 69 sisi sitasi, 2.000 pasangan ko-sitasi (jurnal tertinggi arXiv, bobot 4.511). Kalau build dijalankan tanpa internet, tahap ini gagal dengan `WARNING` dan image tetap memakai `data/derived/*.csv` yang sudah di-commit.

> Catatan: `networkx>=3.2` butuh `scipy` untuk PageRank (sudah ada di `requirements.txt`). Gunicorn sengaja dijalankan **1 worker + 8 thread** karena registry job crawl ada di memori proses; dengan 2 worker, polling status bisa mendarat di worker yang tidak punya job tersebut.


### 2. Jalankan via Docker Compose (port 9034)

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f
docker compose down
```

Akses:

- Halaman 1: <http://localhost:9034/>
- Halaman 2: <http://localhost:9034/pagerank/>
- Health: <http://localhost:9034/health>

### 3. Tanpa Compose

```bash
docker run -d --name slr-pagerank -p 9034:5000 slr-pagerank:latest
```

### Pembagian port host (9001 dst.)

Port **kiri** di `docker-compose.yml` (`"9034:5000"`) dibedakan per mahasiswa:

| Mahasiswa | Port host |
|---|---|
| 1 | 9001 |
| 2 | 9002 |
| 3 | 9003 |
| … | … |
| 33 | 9033 |
| **34 (saya)** | **9034** |

Ganti angka kiri saja; port container tetap `5000`. Baris `container_name` tidak dipakai, jadi Compose membuat nama otomatis (`slr-pagerank-<service>-1`) dan tidak bentrok saat banyak project jalan di satu server.

---

## Endpoint

Halaman 1:

| Path | Fungsi |
|---|---|
| `/` | ringkasan + jurnal ko-sitasi tertinggi + tabel peringkat |
| `/papers`, `/paper/<pid>` | jelajah korpus, detail paper + daftar referensi |
| `/method` | metodologi &amp; batasan |
| `/chart/<name>.png` | `citation-network`, `journal-cocitation`, `journal-heatmap`, `year-distribution`, `top-papers` |
| `/export/<name>.csv` | `papers`, `references`, `citation-edges`, `cocitation-pairs`, `cocitation-journals` |
| `/api/summary`, `/api/graph` | JSON untuk integrasi |

Halaman 2:

| Path | Fungsi |
|---|---|
| `/pagerank/` | form crawl + dashboard hasil |
| `POST /pagerank/api/crawl` | buat job (`seeds`, `max_pages`, `max_depth`) → 202 |
| `/pagerank/api/status/<job_id>` | progres job (polling 1 s) |
| `/pagerank/api/result/<job_id>` | metrik, ranking, pages, edges |
| `/pagerank/chart/<job_id>/<kind>.png` | `pagerank-bar`, `network`, `depth` |
| `/pagerank/download/<job_id>/<name>` | `pages`, `edges`, `ranking`, `metadata` |

---

## Definisi metrik (halaman 1)

- **Sisi sitasi** A → B: daftar referensi paper korpus A memuat paper korpus B (cocok via OpenAlex ID / DOI).
- **Ko-sitasi (X, Y)**: X dan Y muncul bersama di daftar referensi minimal satu paper korpus. Bobot = jumlah paper korpus yang menyitir keduanya.
- **Ko-sitasi jurnal**: bobot semua pasangan karya yang disitir, diagregasi per jurnal sumber karya. Jurnal dengan bobot total terbesar = ko-sitasi tertinggi. Kolom `within_journal_weight` = pasangan di dalam jurnal yang sama.
- **PageRank korpus**: PageRank pada graf sitasi korpus (α = 0.85) — paper yang paling banyak disitir paper korpus lain.

Batasan: hanya paper ber-DOI yang punya daftar referensi; ko-sitasi mencerminkan perilaku mengutip korpus ini, bukan kedekatan konsep absolut.

---

## Push ke GitHub

```bash
git init
git add .
git commit -m "Flask multi-page: SLR citation/co-citation + web crawler & PageRank"
git branch -M main
git remote add origin https://github.com/<username>/slr-pagerank.git
git push -u origin main
```

`.gitignore` sudah mengecualikan `data/outputs/`, `data/cache/`, `.env`, dan `__pycache__`. Dataset turunan (`data/derived/*.csv`) **di-commit** supaya image bisa dibangun tanpa internet; kalau tidak diinginkan, buka komentar di `.gitignore`.

Tanpa `gh` CLI: buat repo kosong dulu di github.com, lalu jalankan perintah di atas (butuh Personal Access Token sebagai password saat `git push`).

---

## Lisensi &amp; kredit

Tugas akademik. Crawler &amp; PageRank diadaptasi dari project `website-pagerank`; data referensi dari [OpenAlex](https://openalex.org) (polite pool, `mailto` di `config.py`).
