"""ICP templates (FR-M03-06). ICP-01 follows FYP-REQ-01."""

ICP_TEMPLATES = {
    "uae-healthcare": {
        "name": "ICP-01 UAE Private Healthcare Providers",
        "description": "Private hospitals and clinic groups in the UAE that are expanding and digitising.",
        "attributes": [
            {"field": "industry", "kind": "categorical", "weight": 9, "label": "Industry",
             "values": ["Hospital", "Hospital group", "Multi-specialty clinic group"],
             "related": ["Clinic", "Diagnostics", "Healthcare"]},
            {"field": "location", "kind": "location", "weight": 8, "label": "Location",
             "values": ["Dubai", "Abu Dhabi", "Sharjah", "Ajman", "Ras Al Khaimah", "Al Ain"],
             "countries": ["United Arab Emirates", "UAE"]},
            {"field": "employees", "kind": "range", "weight": 7, "label": "Company size", "min": 200, "max": 10000},
            {"field": "revenue_usd", "kind": "range", "weight": 4, "label": "Revenue", "min": 20000000},
            {"field": "region", "kind": "categorical", "weight": 5, "label": "Region (emirate)",
             "values": ["Dubai", "Abu Dhabi"], "related": ["Sharjah", "Ajman", "Ras Al Khaimah"]},
            {"field": "beds", "kind": "range", "weight": 5, "label": "Hospital size (beds)", "min": 50, "max": 1500},
            {"field": "budget_usd", "kind": "range", "weight": 4, "label": "Estimated IT budget (USD/yr)",
             "min": 500000},
            {"field": "ownership", "kind": "categorical", "weight": 6, "label": "Ownership",
             "values": ["Private", "Private group"], "related": ["Public-private partnership"]},
            {"field": "tech_signals", "kind": "set", "weight": 5, "label": "Technology signals",
             "values": ["Legacy HIS", "Digital transformation", "New facility", "Hiring IT"]},
        ],
        "exclusions": [
            {"field": "ownership", "op": "eq", "value": "Government", "text": "Government-owned: different buying process"},
        ],
        "needs_text": "Hospital information systems, patient portals, automation of admin work, "
                      "integration with insurance (DHA/DOH), data and reporting for new facilities.",
    },
    "cloud-saas": {
        "name": "ICP-02 Mid-size SaaS companies (CloudPeak)",
        "description": "Software companies moving workloads to the cloud.",
        "attributes": [
            {"field": "industry", "kind": "categorical", "weight": 9, "label": "Industry",
             "values": ["Software", "SaaS"], "related": ["IT services"]},
            {"field": "employees", "kind": "range", "weight": 7, "label": "Company size", "min": 50, "max": 1000},
            {"field": "location", "kind": "location", "weight": 5, "label": "Location",
             "values": [], "countries": ["United Arab Emirates", "Saudi Arabia", "Pakistan"]},
            {"field": "tech_signals", "kind": "set", "weight": 6, "label": "Technology signals",
             "values": ["On-premise servers", "Hiring DevOps", "Cloud migration"]},
        ],
        "exclusions": [],
        "needs_text": "Cloud migration, DevOps automation, cost optimisation.",
    },
}
