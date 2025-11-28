import os
import json
import requests
import uvicorn
import uuid
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List
import google.generativeai as genai
from io import BytesIO
from PIL import Image

# Import your forensics module
from forensics import perform_ela, detect_resolution_mismatch

# --- CONFIGURATION ---
# TODO: Replace with your actual API key
os.environ["GEMINI_API_KEY"] = "AIzaSyCs0cvTBlJqHyVNi54w1PRnTfW18iX3394"
genai.configure(api_key=os.environ["GEMINI_API_KEY"])

model = genai.GenerativeModel('gemini-1.5-flash')

app = FastAPI(title="Bill Extractor with Forensic Guard")

# --- DATA MODELS ---

class BillItem(BaseModel):
    item_name: str
    item_amount: float
    item_rate: float
    item_quantity: float
    flags: List[str] = []

class PageLineItems(BaseModel):
    page_no: str
    bill_items: List[BillItem]

class TamperingAnalysis(BaseModel):
    is_tampered: bool
    confidence_score: str  # High, Medium, Low
    evidence: List[str]

class ResponseData(BaseModel):
    pagewise_line_items: List[PageLineItems]
    total_item_count: int
    reconciled_amount: float
    global_fraud_alerts: List[str] = []
    tampering_report: TamperingAnalysis

class ExtractResponse(BaseModel):
    is_success: bool
    data: ResponseData

class DocumentRequest(BaseModel):
    document: str

# --- HELPER FUNCTIONS ---

def construct_prompt() -> str:
    return """
    You are a Forensic Document Examiner and OCR Expert. 
    
    INPUTS:
    1. The Original Medical Bill.
    2. An ELA (Error Level Analysis) Heatmap of the bill.
    
    ROLE:
    Analyze both images. The ELA heatmap reveals digital editing.
    - Uniform dark areas = Original/Authentic.
    - Bright/Glowing patches = Potential edits (digital text added later).
    - Sharp edges in ELA = Insertion artifacts.

    TASK 1: VISUAL & ELA FORENSICS
    - Does the ELA map show suspicious glowing text boxes?
    - Are there font inconsistencies in the original bill?
    - Is there usage of 'whitener' or blurred regions?

    TASK 2: DATA EXTRACTION
    Extract all line items (Description, Amount, Rate, Qty).
    If Qty is missing, calculate it (Amount/Rate).

    OUTPUT FORMAT (Strict JSON, no markdown):
    {
      "tampering_analysis": {
        "is_tampered": boolean, 
        "confidence_score": "High/Medium/Low",
        "evidence": ["list specific issues like 'ELA glow on Total Amount' or 'Font mismatch'"]
      },
      "bill_items": [
        { "item_name": "...", "item_amount": 0.0, "item_rate": 0.0, "item_quantity": 0.0 },
        ...
      ]
    }
    """

def run_math_checks(items: List[BillItem]) -> tuple[List[BillItem], List[str]]:
    global_alerts = []
    seen_items = set()
    
    for item in items:
        # Check 1: Math Mismatch
        expected_amount = item.item_rate * item.item_quantity
        if abs(expected_amount - item.item_amount) > 0.50:
            item.flags.append(f"Math Error: {item.item_rate}*{item.item_quantity} != {item.item_amount}")
            global_alerts.append(f"Logic Warning: '{item.item_name}' calculation does not match.")

        # Check 2: Duplicates
        item_signature = f"{item.item_name.lower().strip()}_{item.item_amount}"
        if item_signature in seen_items:
            item.flags.append("Duplicate Entry")
            global_alerts.append(f"Logic Warning: Duplicate billing for '{item.item_name}'")
        else:
            seen_items.add(item_signature)

    return items, list(set(global_alerts))

# --- API ENDPOINT ---

@app.post("/extract-bill-data", response_model=ExtractResponse)
async def extract_bill_data(request: DocumentRequest):
    temp_filename = f"temp_{uuid.uuid4()}.jpg"
    
    try:
        # 1. Download and Save Temp File (Needed for OpenCV/Forensics)
        response = requests.get(request.document, stream=True)
        response.raise_for_status()
        
        with open(temp_filename, 'wb') as f:
            f.write(response.content)
            
        # Re-open as PIL for Gemini
        original_image = Image.open(temp_filename)

        # 2. Run Python Forensics (ELA)
        ela_image = perform_ela(temp_filename)
        
        # Optional: Run Resolution Mismatch Check
        # mean_grad, std_grad = detect_resolution_mismatch(temp_filename)
        # You could add logic here: if std_grad is unusually high, append to prompt context.

        # 3. Call AI with BOTH images (Multimodal Forensic Analysis)
        prompt = construct_prompt()
        ai_response = model.generate_content([prompt, original_image, ela_image])
        
        # 4. Parse Response
        raw_text = ai_response.text.replace("```json", "").replace("```", "").strip()
        extracted_json = json.loads(raw_text)
        
        bill_items_data = extracted_json.get("bill_items", [])
        tampering_data = extracted_json.get("tampering_analysis", {
            "is_tampered": False, "confidence_score": "Low", "evidence": []
        })
        
        # 5. Format & Validate Items
        formatted_items = []
        calculated_total = 0.0
        
        for item in bill_items_data:
            try:
                amt = float(str(item.get("item_amount", 0)).replace(",", "").replace("$", ""))
                rate = float(str(item.get("item_rate", 0)).replace(",", "").replace("$", ""))
                qty = float(str(item.get("item_quantity", 0)).replace(",", ""))
                calculated_total += amt
                
                formatted_items.append(BillItem(
                    item_name=item.get("item_name", "Unknown"),
                    item_amount=amt,
                    item_rate=rate,
                    item_quantity=qty
                ))
            except ValueError:
                continue

        # 6. Run Math Logic Checks
        checked_items, logic_alerts = run_math_checks(formatted_items)

        # 7. Merge Alerts
        if tampering_data.get("is_tampered"):
            logic_alerts.append(f"FORENSIC ALERT: {'; '.join(tampering_data.get('evidence', []))}")

        # 8. Construct Final Response
        result_data = ResponseData(
            pagewise_line_items=[
                PageLineItems(page_no="1", bill_items=checked_items)
            ],
            total_item_count=len(checked_items),
            reconciled_amount=round(calculated_total, 2),
            global_fraud_alerts=logic_alerts,
            tampering_report=TamperingAnalysis(**tampering_data)
        )

        return ExtractResponse(is_success=True, data=result_data)

    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        # Cleanup Temp File
        if os.path.exists(temp_filename):
            os.remove(temp_filename)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)