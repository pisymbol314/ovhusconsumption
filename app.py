#!/usr/bin/env python3

from flask import Flask, render_template, request
import ovh
import datetime
import json

from utils import json_to_rows_from_data  # from previous step

app = Flask(__name__)


@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # Get form data
        endpoint = request.form.get('endpoint', 'ovh-us')
        application_key = request.form.get('application_key', '').strip()
        application_secret = request.form.get('application_secret', '').strip()
        consumer_key = request.form.get('consumer_key', '').strip()

        # Validate inputs
        if not all([application_key, application_secret, consumer_key]):
            return render_template('index.html', error="All fields are required.")

        try:
            # Create OVH client with user-provided keys
            client = ovh.Client(
                endpoint=endpoint,
                application_key=application_key,
                application_secret=application_secret,
                consumer_key=consumer_key,
            )

            # Call /services
            services = client.get('/services')
            print(f"Found {len(services)} services")

            # Collect service data
            service_data = []
            customer_code = None

            # Detailed consumption for public cloud projects
            public_cloud_details = {}  # service_id -> list of element dicts

            for service_id in services:
                try:
                    service_details = client.get(f'/services/{service_id}')

                    # Extract customerCode from first service
                    if customer_code is None:
                        contacts = service_details.get('customer', {}).get('contacts', [])
                        if contacts:
                            customer_code = contacts[0].get('customerCode', 'unknown')
                        else:
                            customer_code = 'unknown'

                    # Extract URL
                    route = service_details.get('route')
                    if route and route.get('url'):
                        url = route.get('url')
                    else:
                        url = service_details.get('resource', {}).get('displayName') or str(service_id)

                    billing_plan = service_details.get('billing', {}).get('plan', {})
                    service_type = billing_plan.get('invoiceName', 'N/A')

                    # Get current cost
                    cost = 'N/A'
                    try:
                        consumption = client.get(f'/services/{service_id}/consumption')
                        cost = consumption.get('price', {}).get('value', 'N/A')
                    except Exception:
                        pass

                    # Get forecasted monthly cost
                    monthly_cost = 'N/A'
                    try:
                        forecast = client.get(f'/services/{service_id}/consumption/forecast')
                        monthly_cost = forecast.get('price', {}).get('value', 'N/A')
                    except Exception:
                        pass

                    # If this is a Public Cloud Project, get detailed elements
                    if service_type == "Public Cloud Project":
                        try:
                            elements = client.get(f'/services/{service_id}/consumption/element')
                            normalized = []
                            for e in elements:
                                metadata = {m.get("key"): m.get("value") for m in (e.get("metadata") or [])}
                                region = metadata.get("region", "N/A")
                                resource_uuid = metadata.get("resource_uuid", "N/A")
                                details = e.get("details") or []
                                begin = details[0].get("beginDate") if details else ""
                                end = details[0].get("endDate") if details else ""
                                quantity = details[0].get("quantity") if details else e.get("quantity")

                                normalized.append({
                                    "planCode": e.get("planCode", "N/A"),
                                    "region": region,
                                    "resource_uuid": resource_uuid,
                                    "uniqueId": e.get("uniqueId", "N/A"),
                                    "quantity": quantity,
                                    "price_value": e.get("price", {}).get("value", "N/A"),
                                    "price_text": e.get("price", {}).get("text", ""),
                                    "beginDate": begin,
                                    "endDate": end,
                                })
                            public_cloud_details[str(service_id)] = normalized
                        except Exception:
                            public_cloud_details[str(service_id)] = []

                    service_data.append({
                        'service_id': service_id,
                        'url': url,
                        'service_type': service_type,
                        'cost': cost,
                        'forecasted_monthly_cost': monthly_cost
                    })

                except Exception:
                    service_data.append({
                        'service_id': service_id,
                        'url': 'Error fetching',
                        'service_type': 'N/A',
                        'cost': 'N/A',
                        'forecasted_monthly_cost': 'N/A'
                    })

            # Calculate totals for summary
            total_cost = sum(float(s['cost']) if s['cost'] != 'N/A' else 0 for s in service_data)
            total_forecast = sum(
                float(s['forecasted_monthly_cost']) if s['forecasted_monthly_cost'] != 'N/A' else 0
                for s in service_data
            )

            # -------- New: voucher balance summary --------
            voucher_balances = []
            try:
                # Get list of voucher balance names
                voucher_names = client.get('/me/credit/balance', type='VOUCHER')
                for name in voucher_names:
                    try:
                        balance = client.get(f'/me/credit/balance/{name}')
                        amount = balance.get('amount', {}) or {}
                        voucher_balances.append({
                            "balanceName": balance.get("balanceName", name),
                            "amount_value": amount.get("value", 0),
                            "amount_text": amount.get("text", ""),
                            "currency": amount.get("currencyCode", "USD"),
                        })
                    except Exception:
                        voucher_balances.append({
                            "balanceName": name,
                            "amount_value": 0,
                            "amount_text": "N/A",
                            "currency": "USD",
                        })
            except Exception:
                voucher_balances = []
            # ----------------------------------------------

            return render_template(
                'index.html',
                services=service_data,
                customer_code=customer_code,
                timestamp=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                total_cost=total_cost,
                total_forecast=total_forecast,
                public_cloud_details=public_cloud_details,
                voucher_balances=voucher_balances,
            )

        except ovh.exceptions.APIError as e:
            return render_template('index.html', error=f"API call failed: {str(e)}")
        except Exception as e:
            return render_template('index.html', error=f"Error: {str(e)}")

    # GET: show empty form
    return render_template('index.html')


@app.route('/json-formatter', methods=['GET', 'POST'])
def json_formatter():
    totals_by_service = None
    rows = None
    error = None
    raw_json = ""

    if request.method == 'POST':
        raw_json = request.form.get('raw_json', '').strip()
        if not raw_json:
            error = "Please paste JSON to format."
        else:
            try:
                data = json.loads(raw_json)
                totals_by_service, rows = json_to_rows_from_data(data)
            except json.JSONDecodeError as e:
                error = f"Invalid JSON: {str(e)}"
            except Exception as e:
                error = f"Error processing JSON: {str(e)}"

    return render_template(
        'json_formatter.html',
        error=error,
        raw_json=raw_json,
        totals_by_service=totals_by_service,
        rows=rows,
    )


if __name__ == '__main__':
    # For local dev - accessible from network
    app.run(host='0.0.0.0', port=5000, debug=True)
