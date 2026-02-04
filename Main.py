#!/usr/bin/env python3
"""Aplikasi Pengelola Uang Saku
Fitur:
- Simpan transaksi ke SQLite (income/expense)
- Tambah / edit / hapus transaksi
- Lihat saldo, laporan bulanan, dan daftar transaksi
- Ekspor ke CSV/JSON dan backup DB
- Antarmuka teks sederhana (menu interaktif)
"""

import sqlite3
import os
import sys
from datetime import datetime
import csv
import json
from typing import Optional, Tuple

DB_PATH = "data.db"
DATE_FORMAT = "%Y-%m-%d"

# ANSI colors (simple)
def color(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m"

GREEN = "32"
RED = "31"
YELLOW = "33"
CYAN = "36"
BOLD = "1"


def init_db(path: str = DB_PATH):
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK(type IN ('income','expense')),
            amount REAL NOT NULL CHECK(amount >= 0),
            category TEXT,
            description TEXT,
            date TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def get_connection(path: str = DB_PATH):
    return sqlite3.connect(path)


def format_currency(value: float) -> str:
    return f"Rp {value:,.2f}"


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def prompt_date(prompt: str = "Tanggal (YYYY-MM-DD) [kosong = hari ini]: ") -> str:
    s = input(prompt).strip()
    if s == "":
        return datetime.now().strftime(DATE_FORMAT)
    try:
        # validate
        datetime.strptime(s, DATE_FORMAT)
        return s
    except ValueError:
        print(color("Format tanggal tidak sesuai. Gunakan YYYY-MM-DD.", YELLOW))
        return prompt_date(prompt)


def prompt_amount(prompt: str = "Jumlah: ") -> float:
    s = input(prompt).strip().replace(",", "")
    try:
        val = float(s)
        if val < 0:
            raise ValueError
        return val
    except ValueError:
        print(color("Jumlah tidak valid. Masukkan angka positif.", YELLOW))
        return prompt_amount(prompt)


def add_transaction(t_type: str):
    print(color(f"\nTambah {'Pemasukan' if t_type == 'income' else 'Pengeluaran'}", CYAN))
    amount = prompt_amount("Jumlah (tanpa simbol): ")
    category = input("Kategori (mis. jajan, transport, hadiah): ").strip() or None
    description = input("Keterangan (opsional): ").strip() or None
    date = prompt_date()

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO transactions (type, amount, category, description, date) VALUES (?,?,?,?,?)",
        (t_type, amount, category, description, date),
    )
    conn.commit()
    conn.close()
    print(color("Berhasil menambahkan transaksi.", GREEN))


def compute_balance() -> Tuple[float, float, float]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT SUM(amount) FROM transactions WHERE type='income'")
    income = cur.fetchone()[0] or 0.0
    cur.execute("SELECT SUM(amount) FROM transactions WHERE type='expense'")
    expense = cur.fetchone()[0] or 0.0
    conn.close()
    return income, expense, income - expense


def view_balance():
    income, expense, balance = compute_balance()
    print("\n" + color("=== SALDO ===", BOLD))
    print(f"Total pemasukan : {color(format_currency(income), GREEN)}")
    print(f"Total pengeluaran: {color(format_currency(expense), RED)}")
    print(f"Saldo sekarang   : {color(format_currency(balance), CYAN)}")
    print("\nTransaksi terakhir:")
    list_transactions(limit=10)


def list_transactions(limit: int = 20, offset: int = 0):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, type, amount, category, description, date FROM transactions ORDER BY date DESC, id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    rows = cur.fetchall()
    conn.close()
    if not rows:
        print(color("(Tidak ada transaksi)", YELLOW))
        return

    print(color(f"{'ID':>3}  {'Tipe':<8} {'Jumlah':>14}  {'Tanggal':<10}  {'Kategori':<12}  Keterangan", BOLD))
    for r in rows:
        tid, ttype, amt, cat, desc, date = r
        amt_s = format_currency(amt)
        ttype_s = "Pemasukan" if ttype == "income" else "Pengeluaran"
        amt_colored = color(amt_s, GREEN if ttype == "income" else RED)
        print(f"{tid:>3}  {ttype_s:<8} {amt_colored:>14}  {date:<10}  {str(cat)[:12]:<12}  {str(desc)[:40]}")


def export_csv(path: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, type, amount, category, description, date FROM transactions ORDER BY date, id")
    rows = cur.fetchall()
    conn.close()
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "type", "amount", "category", "description", "date"])
        writer.writerows(rows)
    print(color(f"Diekspor ke {path}", GREEN))


def export_json(path: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, type, amount, category, description, date FROM transactions ORDER BY date, id")
    rows = cur.fetchall()
    conn.close()
    data = [
        {"id": r[0], "type": r[1], "amount": r[2], "category": r[3], "description": r[4], "date": r[5]} for r in rows
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(color(f"Diekspor ke {path}", GREEN))


def monthly_report(year: int, month: int):
    start = f"{year:04d}-{month:02d}-01"
    # compute end by rolling month
    if month == 12:
        end = f"{year+1:04d}-01-01"
    else:
        end = f"{year:04d}-{month+1:02d}-01"

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT type, category, SUM(amount) FROM transactions WHERE date >= ? AND date < ? GROUP BY type, category ORDER BY type",
        (start, end),
    )
    rows = cur.fetchall()
    conn.close()
    if not rows:
        print(color("Tidak ada transaksi pada bulan tersebut.", YELLOW))
        return

    income_total = 0.0
    expense_total = 0.0
    income_by_cat = {}
    expense_by_cat = {}
    for ttype, cat, summ in rows:
        cat = cat or "(lainnya)"
        if ttype == "income":
            income_by_cat[cat] = summ
            income_total += summ
        else:
            expense_by_cat[cat] = summ
            expense_total += summ

    print(color(f"\nLaporan Bulanan: {year:04d}-{month:02d}", BOLD))
    print(f"Total pemasukan : {color(format_currency(income_total), GREEN)}")
    print(f"Total pengeluaran: {color(format_currency(expense_total), RED)}")
    print("\nRincian pemasukan per kategori:")
    for cat, v in sorted(income_by_cat.items(), key=lambda x: -x[1]):
        print(f"  {cat:<15} {format_currency(v):>12}")
    print("\nRincian pengeluaran per kategori:")
    for cat, v in sorted(expense_by_cat.items(), key=lambda x: -x[1]):
        print(f"  {cat:<15} {format_currency(v):>12}")


def delete_transaction(tid: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, type, amount, category, description, date FROM transactions WHERE id = ?", (tid,))
    row = cur.fetchone()
    if not row:
        print(color("Transaksi tidak ditemukan.", YELLOW))
        conn.close()
        return
    print("Menemukan:")
    print(row)
    confirm = input("Yakin hapus transaksi ini? (y/n): ").strip().lower()
    if confirm == "y":
        cur.execute("DELETE FROM transactions WHERE id = ?", (tid,))
        conn.commit()
        print(color("Terhapus.", GREEN))
    else:
        print(color("Dibatalkan.", YELLOW))
    conn.close()


def edit_transaction(tid: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, type, amount, category, description, date FROM transactions WHERE id = ?", (tid,))
    row = cur.fetchone()
    if not row:
        print(color("Transaksi tidak ditemukan.", YELLOW))
        conn.close()
        return
    _, ttype, amt, cat, desc, date = row
    print(color("(Enter untuk tidak mengubah nilai)", YELLOW))
    print(f"Tipe: {ttype}")
    new_type = input(f"Tipe (income/expense) [{ttype}]: ").strip() or ttype
    new_amt = input(f"Jumlah [{amt}]: ").strip() or str(amt)
    new_cat = input(f"Kategori [{cat or ''}]: ").strip() or cat
    new_desc = input(f"Keterangan [{desc or ''}]: ").strip() or desc
    new_date = input(f"Tanggal [{date}]: ").strip() or date
    try:
        new_amt_f = float(new_amt)
        datetime.strptime(new_date, DATE_FORMAT)
    except Exception as e:
        print(color("Nilai tidak valid. Pembaruan dibatalkan.", YELLOW))
        conn.close()
        return
    cur.execute(
        "UPDATE transactions SET type=?, amount=?, category=?, description=?, date=? WHERE id=?",
        (new_type, new_amt_f, new_cat, new_desc, new_date, tid),
    )
    conn.commit()
    conn.close()
    print(color("Transaksi diperbarui.", GREEN))


def backup_db(dest: str):
    if not os.path.exists(DB_PATH):
        print(color("Database tidak ditemukan. Belum ada transaksi.", YELLOW))
        return
    import shutil

    shutil.copy2(DB_PATH, dest)
    print(color(f"Backup tersimpan di {dest}", GREEN))


def restore_db(src: str):
    if not os.path.exists(src):
        print(color("File sumber tidak ditemukan.", YELLOW))
        return
    import shutil

    confirm = input("File DB akan menggantikan DB saat ini. Lanjutkan? (y/n): ").strip().lower()
    if confirm != "y":
        print(color("Dibatalkan.", YELLOW))
        return
    shutil.copy2(src, DB_PATH)
    print(color("Restore selesai.", GREEN))


def prompt_int(prompt: str) -> Optional[int]:
    s = input(prompt).strip()
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        print(color("Masukkan angka valid." , YELLOW))
        return prompt_int(prompt)


def show_menu():
    print("\n" + color("=== Aplikasi Pengelola Uang Saku ===", BOLD))
    print("1. Tambah pemasukan")
    print("2. Tambah pengeluaran")
    print("3. Lihat saldo dan ringkasan")
    print("4. Daftar transaksi")
    print("5. Laporan bulanan")
    print("6. Edit transaksi")
    print("7. Hapus transaksi")
    print("8. Ekspor CSV/JSON")
    print("9. Backup / Restore DB")
    print("0. Keluar")


def main():
    init_db()
    start = input(color("Tekan Enter untuk memulai aplikasi (atau ketik q lalu Enter untuk keluar): ", YELLOW)).strip().lower()
    if start == "q":
        print(color("Keluar.", CYAN))
        return
    while True:
        try:
            show_menu()
            choice = input("Pilih menu: ").strip()
            if choice == "1":
                add_transaction("income")
            elif choice == "2":
                add_transaction("expense")
            elif choice == "3":
                view_balance()
            elif choice == "4":
                n = prompt_int("Berapa baris (enter=20): ") or 20
                list_transactions(limit=n)
            elif choice == "5":
                y = prompt_int("Tahun (YYYY): ")
                m = prompt_int("Bulan (1-12): ")
                if y and m:
                    monthly_report(y, m)
                else:
                    print(color("Tahun dan bulan diperlukan.", YELLOW))
            elif choice == "6":
                tid = prompt_int("ID transaksi yang akan diedit: ")
                if tid:
                    edit_transaction(tid)
            elif choice == "7":
                tid = prompt_int("ID transaksi yang akan dihapus: ")
                if tid:
                    delete_transaction(tid)
            elif choice == "8":
                print("1. Ekspor CSV\n2. Ekspor JSON")
                sub = input("Pilih: ").strip()
                if sub == "1":
                    fn = input("Nama file CSV [transaksi.csv]: ").strip() or "transaksi.csv"
                    export_csv(fn)
                elif sub == "2":
                    fn = input("Nama file JSON [transaksi.json]: ").strip() or "transaksi.json"
                    export_json(fn)
            elif choice == "9":
                print("1. Backup DB\n2. Restore DB")
                sub = input("Pilih: ").strip()
                if sub == "1":
                    fn = input("Nama file backup [backup.db]: ").strip() or "backup.db"
                    backup_db(fn)
                elif sub == "2":
                    fn = input("File DB sumber: ").strip()
                    restore_db(fn)
            elif choice == "0":
                print(color("Terima kasih!", CYAN))
                break
            else:
                print(color("Pilihan tidak valid.", YELLOW))
        except KeyboardInterrupt:
            print("\n" + color("Dibatalkan oleh pengguna.", YELLOW))
        except Exception as e:
            print(color(f"Terjadi kesalahan: {e}", RED))


if __name__ == "__main__":
    main()
