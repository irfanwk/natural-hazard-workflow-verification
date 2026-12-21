# Natural Hazard Approval Workflow — Deterministic Verification Suite

Skrip verifikasi deterministik untuk naskah **Paper 4 (JEPIN)**: *Verifikasi Alur Persetujuan Berjenjang dengan Kontrol Akses Berbasis Peran dan Jejak Audit pada Sistem Pelaporan Dampak Bencana*.

Seluruh nama status, aksi, peran, dan struktur data dalam repositori ini menggunakan istilah konseptual generik yang aman untuk publikasi (tanpa endpoint internal, nama tabel produksi, atau data operasional).

## Cakupan Verifikasi (`verify_paper4.py`)

1. **Matriks Transisi Status–Aksi–Peran (168 kasus):** Pengujian menyeluruh atas seluruh kombinasi `7` status kontrol (`Open`, `In Progress [submitted]`, `In Progress [reviewed]`, `Revise`, `Closed [direct]`, `Closed [approved]`, `Reopen`) × `6` aksi semantik (`Submit`, `Approve Reviewer [Escalate]`, `Approve Reviewer [Direct Close]`, `Approve Approver`, `Revise`, `Reopen`) × `4` peran (`Inputer`, `Reviewer`, `Approver`, `Holding` baca-saja).
   - `10` kombinasi sah diterima, `30` ditolak karena peran tidak berhak (termasuk `2` kasus *Reopen* oleh aktor penutup yang salah), dan `128` ditolak karena aksi tidak berlaku pada status asal (`42/42` permintaan peran `Holding` ditolak).
2. **Penelusuran Ruang Status Terbatas (*Bounded State-Space Exploration*, $L_{\max} \in \{4, 6, 8, 10, 12\}$):**
   - Membandingkan **Rancangan A** (*overwrite-on-return* saat `Revise`/`Reopen`) terhadap **Rancangan B** (*append-only* + *carry-forward*) terhadap 6 properti verifikasi (`P1`–`P6`).
   - Pada $L_{\max} = 12$: `62` status dapat dicapai dan `1.488` permintaan aksi diperiksa; Rancangan A melanggar `P2` dan `P3` pada `57/62` status (`91,9%`), sedangkan Rancangan B mencatat `0` pelanggaran pada seluruh 6 properti.
   - Membuktikan rumus tertutup pertumbuhan ruang status $|S(L_{\max})| = 6L_{\max} - 10$ dan pelanggaran Rancangan A $V_A(L_{\max}) = 6L_{\max} - 15$ untuk $L_{\max} \ge 4$.
3. **Simulasi Jejak Audit Konkret & Pemindaian Mundur Izin *Reopen*:** Membandingkan jejak aksi pada skenario revisi dan skenario penutupan langsung + pembukaan kembali (*direct-close & reopen*).
4. **Analisis *Static Separation of Duty* (SSoD):** Mengevaluasi 5 partisi penugasan aktor terhadap risiko persetujuan mandiri (*self-approval*) pada jalur *direct-close* dan jalur eskalasi.

## Cara Menjalankan

```bash
python3 verify_paper4.py
```

## Berkas Keluaran

- `verification_results.json` — Ringkasan lengkap hasil verifikasi deterministik.
- `transition_matrix_168.csv` — Seluruh 168 kasus uji matriks transisi status × aksi × peran.
- `state_space_sensitivity.csv` — Tabel sensitivitas ruang status untuk $L_{\max} \in \{4, 6, 8, 10, 12\}$.
- `sod_analysis.csv` — Matriks evaluasi 5 partisi peran *Separation of Duty*.
