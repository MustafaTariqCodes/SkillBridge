"""Filtered report exports. CSV, XLSX and PDF use the same authorized dataset."""
import csv, io, datetime
HEAD=['Employee','Department','Skill','Required','Approved','Gap (pts)','Priority']
KEYS=['employee','department','skill','required','current','gap','priority']
def cell(v):
 if v is None:return 'Not assessed'
 if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')):return "'"+v
 return v

def export_report(data,kind):
 values=[HEAD]+[[cell(x[k]) for k in KEYS] for x in data]
 if kind=='xlsx':
  from openpyxl import Workbook
  from openpyxl.styles import Font, PatternFill, Alignment
  from openpyxl.utils import get_column_letter
  wb=Workbook();ws=wb.active;ws.title='Skill gap analysis';ws.append(['SkillBridge | Workforce development']);ws.merge_cells('A1:G1');ws['A1'].font=Font(size=18,bold=True,color='4F46E5');ws.append(['Generated '+datetime.date.today().isoformat()]);ws.merge_cells('A2:G2');ws.append([])
  for row in values:ws.append(row)
  for c in ws[4]:c.fill=PatternFill('solid',fgColor='4F46E5');c.font=Font(color='FFFFFF',bold=True)
  for i,w in enumerate([24,25,27,14,16,14,18],1):ws.column_dimensions[get_column_letter(i)].width=w
  for row in ws.iter_rows(min_row=5):
   for c in row:
    if c.row%2==0:c.fill=PatternFill('solid',fgColor='F1F3FA')
  ws.freeze_panes='A5';ws.auto_filter.ref=ws.dimensions.replace('A1','A4');out=io.BytesIO();wb.save(out);return out.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','xlsx'
 if kind=='pdf':
  from reportlab.lib import colors
  from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
  from reportlab.lib.pagesizes import landscape,A4
  from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
  from xml.sax.saxutils import escape
  out=io.BytesIO();doc=SimpleDocTemplate(out,pagesize=landscape(A4),rightMargin=36,leftMargin=36,topMargin=40,bottomMargin=40);styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='CellText',fontSize=9,leading=12,textColor=colors.HexColor('#17203a')));styles.add(ParagraphStyle(name='HeaderText',fontSize=9,leading=12,textColor=colors.white,fontName='Helvetica-Bold'));story=[Paragraph('SkillBridge | Skill-gap analysis',styles['Title']),Paragraph('Generated '+datetime.date.today().isoformat()+f' &nbsp; | &nbsp; {len(data)} assessed or required skill records',styles['Normal']),Spacer(1,16)];table=Table([[Paragraph(escape(str(v)),styles['HeaderText' if i==0 else 'CellText']) for v in row] for i,row in enumerate(values)],colWidths=[128,125,145,65,75,75,80],repeatRows=1);table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#4F46E5')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F1F3FA')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));story.append(table)
  def footer(c,d):c.setFont('Helvetica',9);c.setFillColor(colors.HexColor('#64748B'));c.drawString(36,22,'SkillBridge | Development report');c.drawRightString(805,22,'Page '+str(d.page))
  doc.build(story,onFirstPage=footer,onLaterPages=footer);return out.getvalue(),'application/pdf','pdf'
 f=io.StringIO();csv.writer(f).writerows(values);return f.getvalue().encode('utf-8-sig'),'text/csv; charset=utf-8','csv'
