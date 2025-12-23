# utils.py
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

def extract_flavor_name(metadatas: list[dict[str, Any]]) -> str:
    """
    Keep your existing implementation or adjust as needed.
    Placeholder here so the json_to_rows function is complete.
    """
    for m in metadatas:
        if m.get("key") == "flavor_name":
            return m.get("value") or "N/A"
    return "N/A"


def json_to_rows_from_data(data: Any) -> Tuple[Dict[str, float], List[Dict[str, Any]]]:
    """
    Core logic from your json_to_csv, but:
    - Works from already-loaded JSON (Python objects)
    - Returns (totals_by_service, rows)
    """
    # Handle both single service object and list of services
    if isinstance(data, dict):
        data = [data]
    elif not isinstance(data, list):
        raise RuntimeError(f"Expected JSON to be a dict or list, got {type(data)}")

    rows: List[Dict[str, Any]] = []
    totals_by_service: Dict[str, float] = {}

    for service in data:
        service_id = service.get("serviceId", "N/A")
        begin = service.get("beginDate") or "N/A"
        end = service.get("endDate") or "N/A"
        totals_by_service.setdefault(service_id, 0.0)

        for element in (service.get("elements") or []):
            plan_code = element.get("planCode") or "N/A"
            elem_price = element.get("price") or {}
            elem_price_value = elem_price.get("value")
            element_quantity = element.get("quantity")
            details = element.get("details") or []

            if details:
                det_qs = [(d.get("quantity") or 0) for d in details]
                sum_det_q = sum(det_qs)
                for i, det in enumerate(details):
                    unique_id = det.get("uniqueId") or "N/A"
                    flavor_name = extract_flavor_name(det.get("metadatas") or [])
                    qty_detail = det.get("quantity")
                    if qty_detail is None:
                        qty_detail = element_quantity if element_quantity is not None else 1

                    numeric_total = None
                    if elem_price_value is not None:
                        try:
                            ev = float(elem_price_value)
                            if element_quantity and isinstance(element_quantity, (int, float)) and element_quantity != 0:
                                per_unit = ev / float(element_quantity)
                                numeric_total = per_unit * float(qty_detail)
                            elif sum_det_q > 0:
                                per_unit = ev / float(sum_det_q)
                                numeric_total = per_unit * float(det_qs[i])
                            else:
                                numeric_total = ev
                        except Exception:
                            numeric_total = None

                    total_price_field = numeric_total if numeric_total is not None else "N/A"
                    if numeric_total is not None:
                        totals_by_service[service_id] += numeric_total

                    rows.append({
                        "serviceId": service_id,
                        "start_date": begin,
                        "end_date": end,
                        "plancode": plan_code,
                        "flavor_name": flavor_name,
                        "uniqueId": unique_id,
                        "quantity": qty_detail,
                        "total_price": total_price_field,
                    })
            else:
                total_price_field = elem_price_value if elem_price_value is not None else "N/A"
                if elem_price_value is not None:
                    try:
                        totals_by_service[service_id] += float(elem_price_value)
                    except Exception:
                        pass
                rows.append({
                    "serviceId": service_id,
                    "start_date": begin,
                    "end_date": end,
                    "plancode": plan_code,
                    "flavor_name": "N/A",
                    "uniqueId": "N/A",
                    "quantity": element_quantity,
                    "total_price": total_price_field,
                })

    # Recompute totals_by_service from rows (same as your original)
    totals_by_service = {}
    for r in rows:
        sid = r.get("serviceId", "N/A")
        tp = r.get("total_price")
        try:
            val = float(tp) if tp is not None and tp != "N/A" else None
        except Exception:
            val = None
        if val is not None:
            totals_by_service[sid] = totals_by_service.get(sid, 0.0) + val

    # Format numeric total_price values to 2 decimals for display
    for r in rows:
        tp = r["total_price"]
        if isinstance(tp, (int, float)):
            r["total_price"] = f"{tp:.2f}"

    return totals_by_service, rows
