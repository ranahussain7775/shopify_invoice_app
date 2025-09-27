import os
import shopify
from flask import Flask, render_template, Response, abort, request, send_file
from dotenv import load_dotenv
from weasyprint import HTML, CSS
import qrcode
import base64
from io import BytesIO
import zipfile
import datetime
import time

# .env file theke gopon tottho load kora
load_dotenv()

# Flask app initialize kora
app = Flask(__name__)
app.config['PROPAGATE_EXCEPTIONS'] = True

# Shopify API-er sathe songjog sthapon
try:
    SHOP_URL = os.getenv("SHOPIFY_SHOP_URL")
    API_KEY = os.getenv("SHOPIFY_API_KEY")
    API_PASSWORD = os.getenv("SHOPIFY_API_PASSWORD")
    API_VERSION = '2024-04'
    shop_url = f"https://{API_KEY}:{API_PASSWORD}@{SHOP_URL}/admin/api/{API_VERSION}"
    shopify.ShopifyResource.set_site(shop_url)
    print("Shopify-er sathe safolbhabe songjukto hoyeche!")
except Exception as e:
    print(f"Shopify songjoge truti: {e}")

# Kendrio helper function ja order details, image ebong QR code firiye dey
def fetch_and_prepare_order_details(order_id):
    try:
        time.sleep(0.5) 
        order = shopify.Order.find(order_id)
        if not order:
            return None

        for item in order.line_items:
            try:
                time.sleep(0.5)
                product = shopify.Product.find(item.product_id)
                item.image_url = product.images[0].src if product.images else "https://placehold.co/80x80/eee/ccc?text=No+Image"
            except Exception:
                item.image_url = "https://placehold.co/80x80/eee/ccc?text=Error"

        qr_data = "https://dazzleusa.store/"
        qr = qrcode.QRCode(version=1, box_size=10, border=2)
        qr.add_data(qr_data)
        qr.make(fit=True)
        img = qr.make_image(fill='black', back_color='white')
        
        buffered = BytesIO()
        img.save(buffered, format="PNG")
        order.qr_code_image = base64.b64encode(buffered.getvalue()).decode('utf-8')
        
        return order
    except Exception as e:
        print(f"Order details fetch korte truti {order_id}: {e}")
        return None

# Mul page, jekhane sob order dekhano ebong filter kora hobe
@app.route('/')
def index():
    try:
        payment_status = request.args.get('payment_status', 'any')
        fulfillment_status = request.args.get('fulfillment_status', 'any')
        params = {'limit': 250, 'status': 'any', 'order': 'created_at DESC'}
        if payment_status != 'any':
            params['financial_status'] = payment_status
        if fulfillment_status != 'any':
            params['fulfillment_status'] = fulfillment_status
        orders = shopify.Order.find(**params)
        return render_template('index.html', orders=orders, payment_status=payment_status, fulfillment_status=fulfillment_status)
    except Exception as e:
        return f"Order ante somossa hoyeche: {e}"

# PDF invoice generate korar jonno (ekok)
@app.route('/invoice/<int:order_id>')
def generate_invoice(order_id):
    order_data = fetch_and_prepare_order_details(order_id)
    if not order_data:
        return abort(404, "Could not find order data.")

    html_string = render_template('invoice_template.html', order=order_data, qr_code_image=order_data.qr_code_image)
    pdf_style = CSS(string='@page { size: A5 landscape; margin: 0.7cm; }')
    pdf_bytes = HTML(string=html_string).write_pdf(stylesheets=[pdf_style])
    filename = f"Invoice-{order_data.name.replace('#','')}.pdf"
    
    action = request.args.get('action', 'view') 
    disposition = 'attachment' if action == 'download' else 'inline'
    
    return Response(pdf_bytes, mimetype="application/pdf", headers={"Content-Disposition": f"{disposition}; filename=\"{filename}\""})

# Notun route: ekadhik PDF ke ZIP kore download korar jonno
@app.route('/download-zip')
def download_zip():
    order_ids_str = request.args.get('order_ids')
    if not order_ids_str:
        return "No order IDs provided", 400
    order_ids = order_ids_str.split(',')
    memory_file = BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for order_id in order_ids:
            order_data = fetch_and_prepare_order_details(int(order_id))
            if order_data:
                html_string = render_template('invoice_template.html', order=order_data, qr_code_image=order_data.qr_code_image)
                pdf_style = CSS(string='@page { size: A5 landscape; margin: 0.7cm; }')
                pdf_bytes = HTML(string=html_string).write_pdf(stylesheets=[pdf_style])
                filename = f"Invoice-{order_data.name.replace('#','')}.pdf"
                zf.writestr(filename, pdf_bytes)
    memory_file.seek(0)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    zip_filename = f"Invoices_{timestamp}.zip"
    return send_file(memory_file, download_name=zip_filename, as_attachment=True, mimetype='application/zip')

if __name__ == '__main__':
    app.run(debug=True)

