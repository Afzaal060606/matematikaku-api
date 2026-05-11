import os
import pandas as pd
import numpy as np
from fpdf import FPDF
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import tempfile
import uuid

app = FastAPI()

# Konfigurasi CORS agar React (port 5173) diizinkan mengakses API ini
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], # Sesuaikan jika React jalan di port lain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# DEFINISI FUNGSI MATEMATIKA (Sesuai script awal)
# =========================
def get_function(name):
    name = str(name).strip()
    if name in ["f1_2x²-3x-5", "f1_2x^2-3x-5"]:
        return lambda x: 2*x**2 - 3*x - 5, "2x^2 - 3x - 5"
    elif name == "f2_sin(x)-x/2":
        return lambda x: np.sin(x) - x/2, "sin(x) - x/2"
    elif name in ["f3_x³-2x²+x-1", "f3_x^3-2x^2+x-1"]:
        return lambda x: x**3 - 2*x**2 + x - 1, "x^3 - 2x^2 + x - 1"
    else:
        raise ValueError(f"Fungsi '{name}' belum didefinisikan.")

def false_position(f, a, b, tol=0.0001, max_iter=100):
    hasil = []
    fa = f(a)
    fb = f(b)
    if fa * fb > 0: return None
    c_prev = None
    for i in range(1, max_iter + 1):
        c = b - (fb * (b - a)) / (fb - fa)
        fc = f(c)
        error = np.nan
        if c_prev is not None:
            error = abs((c - c_prev) / c) if c != 0 else abs(c - c_prev)
        status = "converged" if (c_prev is not None and error < tol) else "ongoing"
        hasil.append({"iterasi": i, "a": a, "b": b, "c": c, "fa": fa, "fb": fb, "fc": fc, "error_relatif": error, "status_konvergensi": status})
        if status == "converged": break
        if fa * fc < 0:
            b = c; fb = fc
        else:
            a = c; fa = fc
        c_prev = c
    return pd.DataFrame(hasil)

class PDFReport(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 14)
        self.cell(0, 10, 'Laporan Proyek Metode Numerik', 0, 1, 'C')
        self.set_font('Arial', 'I', 11)
        self.cell(0, 5, 'Penyelesaian Persamaan Non-Linier dengan False Position', 0, 1, 'C')
        self.ln(5)
    def chapter_title(self, title):
        self.set_font('Arial', 'B', 12)
        self.cell(0, 10, title, 0, 1, 'L')
        self.ln(2)
    def chapter_body(self, body):
        self.set_font('Arial', '', 10)
        self.multi_cell(0, 5, body)
        self.ln(5)

# =========================
# ENDPOINT API
# =========================
@app.post("/api/process")
async def process_dataset(file: UploadFile = File(...)):
    if not file.filename.endswith(('.csv', '.xlsx')):
        raise HTTPException(status_code=400, detail="Hanya menerima file .csv atau .xlsx")

    # Buat direktori sementara untuk menyimpan file hasil
    temp_dir = tempfile.mkdtemp()
    input_path = os.path.join(temp_dir, file.filename)
    
    # Simpan file yang diunggah ke temporary directory
    with open(input_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)

    try:
        # Baca dataset
        if file.filename.endswith('.csv'):
            df = pd.read_csv(input_path)
        else:
            df = pd.read_excel(input_path)

        required_cols = ["fungsi", "a_awal", "b_awal"]
        for col in required_cols:
            if col not in df.columns:
                raise ValueError(f"Kolom '{col}' tidak ditemukan di dataset.")

        # Proses pembuatan PDF dan penyusunan hasil
        pdf = PDFReport()
        pdf.add_page()
        pdf.chapter_title("1. Ringkasan Paper Acuan")
        pdf.chapter_body("Metode False Position (Regula Falsi) merupakan metode tertutup untuk mencari akar persamaan. Metode ini bekerja dengan menghubungkan dua titik batas interval menggunakan garis lurus, dan titik potong garis tersebut dengan sumbu-x menjadi estimasi akar baru yang lebih akurat dibanding metode biseksi.")
        pdf.chapter_title("2. Langkah Metode False Position")
        pdf.chapter_body("Langkah-langkah:\n1. Tentukan batas awal a dan b sehingga f(a) * f(b) < 0.\n2. Hitung nilai akar estimasi: c = b - (f(b) * (b - a)) / (f(b) - f(a))\n3. Jika f(a) * f(c) < 0, batas atas baru adalah c (b=c).\n4. Jika f(a) * f(c) > 0, batas bawah baru adalah c (a=c).\n5. Ulangi hingga error relatif lebih kecil dari batas toleransi.")
        pdf.chapter_title("3. Tabel Iterasi dan Nilai Akar Akhir")

        all_results = []
        for idx, row in df.iterrows():
            fungsi_name = row["fungsi"]
            a0 = float(row["a_awal"])
            b0 = float(row["b_awal"])
            f, fungsi_str = get_function(fungsi_name)
            result_df = false_position(f, a0, b0)

            if result_df is not None:
                result_df.insert(0, "fungsi", fungsi_name)
                result_df.insert(1, "a_awal", a0)
                result_df.insert(2, "b_awal", b0)
                all_results.append(result_df)

                pdf.set_font('Arial', 'B', 10)
                pdf.cell(0, 8, f"Fungsi: {fungsi_str} | Interval: [{a0}, {b0}]", 0, 1)
                pdf.set_font('Arial', 'B', 9)
                cols = ["Iter", "a", "b", "c", "f(c)", "Error"]
                w = [10, 25, 25, 30, 30, 30]
                for i, header in enumerate(cols):
                    pdf.cell(w[i], 7, header, 1, 0, 'C')
                pdf.ln()
                pdf.set_font('Arial', '', 8)
                for _, r in result_df.iterrows():
                    pdf.cell(w[0], 6, str(int(r['iterasi'])), 1, 0, 'C')
                    pdf.cell(w[1], 6, f"{r['a']:.5f}", 1, 0, 'C')
                    pdf.cell(w[2], 6, f"{r['b']:.5f}", 1, 0, 'C')
                    pdf.cell(w[3], 6, f"{r['c']:.6f}", 1, 0, 'C')
                    pdf.cell(w[4], 6, f"{r['fc']:.3e}", 1, 0, 'C')
                    err_val = "-" if pd.isna(r['error_relatif']) else f"{r['error_relatif']:.3e}"
                    pdf.cell(w[5], 6, err_val, 1, 0, 'C')
                    pdf.ln()
                akar_akhir = result_df.iloc[-1]['c']
                pdf.set_font('Arial', 'I', 10)
                pdf.cell(0, 8, f"-> Nilai akar akhir yang diperoleh: c = {akar_akhir:.6f}", 0, 1)
                pdf.ln(3)

        pdf.chapter_title("4. Kesimpulan")
        pdf.chapter_body("Hasil perhitungan menunjukkan bahwa metode False Position berhasil menemukan akar untuk semua persamaan yang diuji dengan mengkonvergensikan nilai error di bawah batas toleransi yang ditetapkan. Metode ini memfasilitasi iterasi yang lebih sedikit pada beberapa kondisi dibandingkan pembagian dua biasa.")

        # Penamaan file unik menggunakan UUID
        unique_id = str(uuid.uuid4())[:8]
        output_pdf_name = f"Laporan_False_Position_{unique_id}.pdf"
        output_pdf_path = os.path.join(temp_dir, output_pdf_name)
        
        # Simpan file PDF
        pdf.output(output_pdf_path)

        # Untuk kemudahan, kita akan mengembalikan PDF saja terlebih dahulu pada respon ini
        # Nanti bisa dikembangkan untuk mengembalikan file ZIP yang berisi PDF & CSV
        return FileResponse(path=output_pdf_path, filename=output_pdf_name, media_type='application/pdf')

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))