import os
import uuid
from datetime import datetime
from flask import Flask, request, render_template_string, jsonify, send_file, abort
import fitz  # PyMuPDF

app = Flask(__name__)
UPLOAD_FOLDER = "cloud_uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

SHOP_SECRET = os.environ.get("SHOP_SECRET", "change-this-secret-key")
PRICES = {"bw_page": 2, "color_page": 10, "photo_4x6": 20}
jobs = []

def check_auth():
    if request.headers.get("X-Shop-Key") != SHOP_SECRET:
        abort(401)

MOBILE_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Quick Print Upload</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 460px; margin: 20px auto; padding: 16px; background: #f4f6f8; }
    .card { background: white; padding: 20px; border-radius: 12px; box-shadow: 0 2px 10px rgba(0,0,0,0.08); }
    h2 { margin-top: 0; }
    label { display: block; margin-top: 14px; font-weight: 600; font-size: 14px; }
    input, select, button { width: 100%; padding: 12px; margin-top: 6px; border-radius: 8px; border: 1px solid #ccc; box-sizing: border-box; font-size: 16px; }
    button { background: #1a73e8; color: white; border: none; font-weight: bold; margin-top: 20px; cursor: pointer; }
    .hidden { display: none; }
    .success { background: #e6f4ea; color: #137333; padding: 16px; border-radius: 8px; margin-top: 16px; text-align: center; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Send to Print</h2>
    <form id="uploadForm">
      <label>Your Name (for Token)</label>
      <input type="text" name="customer" placeholder="e.g. Rahul" required>

      <label>Print Type</label>
      <select name="job_type" id="jobType" onchange="toggleOptions()">
        <option value="document">Document / Xerox (PDF)</option>
        <option value="photo">Photo Print (JPG / PNG)</option>
      </select>

      <label>Select File</label>
      <input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png" required>

      <div id="docOptions">
        <label>Color Mode</label>
        <select name="color">
          <option value="bw">Black & White (Rs {{ prices.bw_page }}/page)</option>
          <option value="color">Color (Rs {{ prices.color_page }}/page)</option>
        </select>
        <label>Sides</label>
        <select name="sides">
          <option value="single">Single-Sided</option>
          <option value="double">Double-Sided</option>
        </select>
      </div>

      <label>Number of Copies</label>
      <input type="number" name="copies" value="1" min="1" max="100" required>

      <button type="submit">Send & Print Now</button>
    </form>
    <div id="result" class="success hidden"></div>
  </div>

  <script>
    function toggleOptions() {
      const type = document.getElementById('jobType').value;
      document.getElementById('docOptions').classList.toggle('hidden', type === 'photo');
    }
    document.getElementById('uploadForm').onsubmit = async (e) => {
      e.preventDefault();
      const btn = e.target.querySelector('button');
      btn.disabled = true; btn.innerText = "Sending...";
      const res = await fetch('/upload', { method: 'POST', body: new FormData(e.target) });
      const data = await res.json();
      const resBox = document.getElementById('result');
      resBox.classList.remove('hidden');
      resBox.innerHTML = `<h3>Token #${data.token}</h3>
        <p>Pages/Items: <b>${data.pages}</b> &times; ${data.copies} copies</p>
        <p style="font-size:22px;">Pay at Counter: <b>Rs ${data.amount}</b></p>`;
      btn.disabled = false; btn.innerText = "Send Another File";
      e.target.reset(); toggleOptions();
    };
  </script>
</body>
</html>
"""

COUNTER_HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>Shop Print Counter</title>
  <meta http-equiv="refresh" content="5">
  <style>
    body { font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; }
    h1 { margin: 0 0 16px; color: #0f172a; }
    table { width: 100%; border-collapse: collapse; background: white; border-radius: 12px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.06); }
    th, td { padding: 16px; text-align: left; border-bottom: 1px solid #e2e8f0; font-size: 16px; }
    th { background: #1e293b; color: white; }
    .badge { padding: 6px 12px; border-radius: 20px; font-weight: bold; }
    .paid { background: #dcfce7; color: #166534; }
    button { padding: 10px 16px; border: none; border-radius: 8px; cursor: pointer; font-weight: bold; font-size: 15px; }
    .btn-pay { background: #16a34a; color: white; }
    .btn-print { background: #2563eb; color: white; margin-right: 8px; }
  </style>
</head>
<body>
  <h1>Shop Print & Xerox Counter</h1>
  <table>
    <tr>
      <th>Token</th>
      <th>Time</th>
      <th>Customer</th>
      <th>Details</th>
      <th>Collect Cash/UPI</th>
      <th>Printer Status</th>
      <th>Counter Action</th>
    </tr>
    {% for j in jobs|reverse %}
    <tr>
      <td><b style="font-size:20px;">#{{ j.token }}</b></td>
      <td>{{ j.time }}</td>
      <td>{{ j.customer }}</td>
      <td>{{ j.filename }}<br><small style="color:#64748b;">{{ j.specs }}</small></td>
      <td><b style="font-size:20px; color:#b45309;">Rs {{ j.amount }}</b></td>
      <td>{{ j.status }}</td>
      <td>
        {% if not j.paid %}
          <button class="btn-print" onclick="actionJob('{{ j.id }}', 'reprint')">Re-Print</button>
          <button class="btn-pay" onclick="actionJob('{{ j.id }}', 'pay')">Paid & Done</button>
        {% else %}
          <span class="badge paid">PAID</span>
        {% endif %}
      </td>
    </tr>
    {% endfor %}
  </table>
  <script>
    async function actionJob(id, action) {
      await fetch(`/counter/job/${id}/${action}`, { method: 'POST' });
      location.reload();
    }
  </script>
</body>
</html>
"""

@app.route("/")
def mobile_page():
    return render_template_string(MOBILE_HTML, prices=PRICES)

@app.route("/counter")
def counter_page():
    return render_template_string(COUNTER_HTML, jobs=jobs)

@app.route("/upload", methods=["POST"])
def upload_file():
    file = request.files["file"]
    customer = request.form.get("customer", "Walk-in")
    job_type = request.form.get("job_type", "document")
    color = request.form.get("color", "bw")
    sides = request.form.get("sides", "single")
    copies = int(request.form.get("copies", 1))

    job_id = str(uuid.uuid4())[:8]
    token = len(jobs) + 101
    filepath = os.path.join(UPLOAD_FOLDER, f"{job_id}_{file.filename}")
    file.save(filepath)

    if job_type == "document" and filepath.lower().endswith(".pdf"):
        doc = fitz.open(filepath)
        pages = len(doc)
        doc.close()
        rate = PRICES["color_page"] if color == "color" else PRICES["bw_page"]
        amount = pages * copies * rate
        specs = f"{pages} pg | {color.upper()} | {sides} | {copies} copies"
    else:
        pages = 1
        amount = copies * PRICES["photo_4x6"]
        specs = f"Photo | {copies} copies"

    jobs.append({
        "id": job_id, "token": token,
        "time": datetime.now().strftime("%I:%M %p"),
        "customer": customer, "filename": file.filename,
        "filepath": filepath, "job_type": job_type,
        "color": color, "sides": sides, "copies": copies,
        "pages": pages, "amount": amount, "specs": specs,
        "status": "Queued for Printer", "printed": False, "paid": False
    })
    return jsonify({"token": token, "pages": pages, "copies": copies, "amount": amount})

@app.route("/api/next-job")
def next_job():
    check_auth()
    for j in jobs:
        if not j["printed"] and os.path.exists(j["filepath"]):
            return jsonify({"job": j})
    return jsonify({"job": None})

@app.route("/api/download/<job_id>")
def download_job(job_id):
    check_auth()
    for j in jobs:
        if j["id"] == job_id and os.path.exists(j["filepath"]):
            return send_file(j["filepath"], as_attachment=True)
    abort(404)

@app.route("/api/complete-job/<job_id>", methods=["POST"])
def complete_job(job_id):
    check_auth()
    for j in jobs:
        if j["id"] == job_id:
            j["printed"] = True
            j["status"] = "Printed (Collect Payment)"
            if os.path.exists(j["filepath"]):
                os.remove(j["filepath"])  # Delete from cloud immediately after printing
    return jsonify({"ok": True})

@app.route("/counter/job/<job_id>/<action>", methods=["POST"])
def counter_action(job_id, action):
    for j in jobs:
        if j["id"] == job_id:
            if action == "pay":
                j["paid"] = True
                j["status"] = "Completed"
                if os.path.exists(j["filepath"]):
                    os.remove(j["filepath"])
            elif action == "reprint":
                if os.path.exists(j["filepath"]):
                    j["printed"] = False
                    j["status"] = "Re-Printing..."
                else:
                    j["status"] = "File already deleted (ask customer to re-send)"
    return jsonify({"ok": True})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
