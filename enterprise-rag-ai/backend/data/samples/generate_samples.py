"""Generate synthetic policy documents, not real company data."""
from pathlib import Path
import fitz
from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
import json
root=Path(__file__).resolve().parent

(root/"employee_policy.txt").write_text("Department: Employee\nVersion: 2026\nAnnual leave allowance is 18 days for employees.\nEmployees request leave in the employee portal.\n")
(root/"hr_policy.md").write_text("Department: HR\nVersion: 2026\n# Annual leave\nHR team members receive 24 days of annual leave.\n# Approval\nHR director approves requests longer than five days.\n")
(root/"directory.csv").write_text("Employee,Department,Annual Leave,Office\nRahul,Engineering,20 days,Rajkot\nMira,Finance,22 days,Ahmedabad\n")
(root/"inventory.json").write_text(json.dumps([{"asset":"LAP-402","department":"IT","warranty":"36 months"},{"asset":"PRN-111","department":"Facilities","warranty":"12 months"}],indent=2))
doc=Document()
doc.add_paragraph("Department: Finance\nVersion: 2026")
doc.add_heading("Expense limits", level=1)
table=doc.add_table(rows=0, cols=2)
for a,b in [("Expense","Limit"),("Meals","INR 800"),("Taxi","INR 1500")]:
    cells=table.add_row().cells
    cells[0].text=a;cells[1].text=b
doc.save(root/"finance.docx")
wb=Workbook();ws=wb.active;ws.title="Training"
ws.append(["Course","Duration","Department"]);ws.append(["Data security","3 hours","IT"]);ws.append(["Workplace safety","2 hours","HR"])
wb.save(root/"training.xlsx")

doc=fitz.open()
p=doc.new_page()
p.insert_text((50,55),"Department: IT",fontsize=11)
p.insert_text((50,72),"Version: 2026",fontsize=11)
p.insert_text((50,110),"Security policy",fontsize=20)
p.insert_text((50,145),"Passwords must be at least 14 characters long.",fontsize=12)
p=doc.new_page()
p.insert_text((50,55),"Support contacts",fontsize=20)
for x in [50,250,450]:
    p.draw_line((x,90),(x,180))
for y in [90,120,150,180]:
    p.draw_line((50,y),(450,y))
for y,a,b in [(110,"Service","Extension"),(140,"Helpdesk","4001"),(170,"Security","4002")]:
    p.insert_text((60,y),a,fontsize=12);p.insert_text((260,y),b,fontsize=12)
doc.save(root/"it_policy.pdf")
doc.close()
try: font=ImageFont.truetype("DejaVuSans.ttf",48)
except OSError: font=ImageFont.load_default(size=48)
image=Image.new("RGB",(1500,500),"white")
draw=ImageDraw.Draw(image)
draw.text((60,80),"Facilities emergency desk",fill="black",font=font)
draw.text((60,170),"Call extension 7788 for urgent repairs.",fill="black",font=font)
image.save(root/"facilities.png")
image.save(root/"facilities.jpg",quality=95)
image.save(root/"facilities.jpeg",quality=90)
image2=Image.new("RGB",(1500,500),"white")
ImageDraw.Draw(image2).text((60,100),"Visitor badge expires after 8 hours.",font=font,fill="black")
doc=fitz.open();p=doc.new_page(width=750,height=250)
from io import BytesIO
buf=BytesIO();image2.save(buf,format="PNG")
p.insert_image(p.rect,stream=buf.getvalue())
doc.save(root/"scanned_visitors.pdf");doc.close()
