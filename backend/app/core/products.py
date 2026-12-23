"""Single source of truth for Vistaro product names, motives, and accent colors."""

TAGLINE = "One connected business. Specialised intelligence. Coordinated action."

PRODUCTS = [
    {
        "key": "orbit",
        "name": "Orbit",
        "motive": "Tell me your goal and I will get the work moving.",
        "accent_color": "#1E3A5F",
        "accent_name": "Deep Navy",
        "agents": ["Autopilot Goal Agent", "Business Ops Agent"],
        "route": "/app/orbit",
    },
    {
        "key": "lens",
        "name": "Lens",
        "motive": "Know how your brand looks to people and to AI.",
        "accent_color": "#EC4899",
        "accent_name": "Pink",
        "agents": ["Brand Audit Agent", "AI Visibility Agent", "Competitor and Market Watch Agent"],
        "route": "/app/lens",
    },
    {
        "key": "dream",
        "name": "Dream",
        "motive": "Create on-brand content without a content team.",
        "accent_color": "#8B5CF6",
        "accent_name": "Violet",
        "agents": ["Content and Campaign Agent"],
        "route": "/app/dream",
    },
    {
        "key": "lead_master",
        "name": "Lead Master",
        "motive": "Never let an enquiry go cold.",
        "accent_color": "#14B8A6",
        "accent_name": "Teal",
        "agents": ["Lead Scoring Agent", "Lead Nurture and Follow-up Agent"],
        "route": "/app/leads",
    },
    {
        "key": "store_manager",
        "name": "Store Manager",
        "motive": "Sell, and answer buyers quickly.",
        "accent_color": "#F97316",
        "accent_name": "Orange",
        "agents": ["Store Operations Agent", "Customer Support Agent"],
        "route": "/app/store",
    },
    {
        "key": "engagement",
        "name": "Engagement Tracking",
        "motive": "Know what will work and what did.",
        "accent_color": "#0EA5E9",
        "accent_name": "Sky Blue",
        "agents": ["Predictive and Experiment Agent"],
        "route": "/app/engagement",
    },
    {
        "key": "sentinel",
        "name": "Sentinel",
        "motive": "Nothing public happens without your control.",
        "accent_color": "#1E3A5F",
        "accent_name": "Deep Navy",
        "agents": ["Policy, Approval and Audit Layer"],
        "route": "/app/sentinel",
    },
]
