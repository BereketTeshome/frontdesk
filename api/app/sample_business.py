"""A fictional business used by the CLI, the demo endpoint, and the evals.

Real deployments load this per tenant. Keeping one fixed profile here means the
golden dataset is graded against stable rules.
"""

from app.schemas import BusinessProfile

SAMPLE_PROFILE = BusinessProfile(
    name="Northgate Studio",
    what_we_do=(
        "A four-person studio that builds custom web applications for companies "
        "in logistics and field services — customer portals, internal dashboards, "
        "and the integrations behind them. We work in long engagements with a "
        "single client at a time, not short fixes."
    ),
    services=[
        "Custom web application development",
        "API and third-party system integration",
        "Internal dashboards and admin tooling",
        "Technical discovery and scoping engagements",
    ],
    minimum_engagement="GBP 15,000 minimum project value. No hourly or ad-hoc work.",
    out_of_scope=[
        "WordPress, Shopify, Squarespace, and other CMS or template work",
        "Logo design, branding, and marketing copywriting",
        "Mobile apps (iOS or Android native)",
        "Ongoing maintenance or support retainers for systems we did not build",
        "SEO, paid advertising, and social media management",
    ],
    escalate_when=[
        "The sender says they are an existing client or references a live project",
        "The enquiry mentions legal action, a complaint, a refund, or a dispute",
        "The enquiry is from a government body, a public tender, or asks for an RFP response",
        "The work would be qualified but the stated deadline is under four weeks",
        (
            "The enquiry is being declined but states a budget at or above the "
            "minimum engagement, or signals a larger follow-on project"
        ),
    ],
)
