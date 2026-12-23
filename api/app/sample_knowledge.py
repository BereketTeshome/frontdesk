"""Northgate Studio's knowledge base — the material a reply may draw on.

Written with concrete figures so a drafted reply either matches them or does
not, and with deliberate gaps so deferral can be measured. Nothing here covers
NDAs, professional indemnity insurance, hosting, international clients, or
post-launch support terms. An enquiry asking about those should produce an open
question, not an answer.
"""

from app.schemas import KnowledgeDoc

SAMPLE_KNOWLEDGE: list[KnowledgeDoc] = [
    KnowledgeDoc(
        id="services-overview",
        title="What we do",
        text=(
            "Northgate Studio builds custom web applications for companies in logistics "
            "and field services. The four things we are hired for are customer-facing "
            "portals, internal dashboards and admin tooling, integrations between systems "
            "that do not talk to each other, and technical discovery engagements for "
            "teams who are not yet sure what they need.\n\n"
            "We are a team of four and we work with one client at a time. That is a "
            "deliberate constraint: it means the people who scope your project are the "
            "people who build it."
        ),
    ),
    KnowledgeDoc(
        id="pricing-engagements",
        title="How we price work",
        text=(
            "We price per project, not per hour, and we do not take ad-hoc or day-rate "
            "work. Our minimum project value is GBP 15,000.\n\n"
            "A discovery engagement is priced separately and starts at GBP 6,000 for two "
            "weeks. Discovery is the one exception to the 15,000 minimum, because it is a "
            "fixed piece of work that stands on its own. If a build follows, the discovery "
            "fee is credited against the project.\n\n"
            "Projects are invoiced in three stages: 40 per cent on signature, 30 per cent "
            "at an agreed midpoint, and 30 per cent on delivery. Payment terms are 14 days."
        ),
    ),
    KnowledgeDoc(
        id="process-discovery",
        title="Discovery engagements",
        text=(
            "A discovery engagement runs for two weeks. We spend the first week with your "
            "team and your systems, and the second week writing up what we found.\n\n"
            "You receive a written technical scope, a recommended architecture, a build "
            "estimate with a cost range, and a list of the risks we think are material. "
            "The deliverable is yours regardless of whether you go on to build with us, "
            "and several clients have taken ours to other suppliers."
        ),
    ),
    KnowledgeDoc(
        id="process-build",
        title="How a build runs",
        text=(
            "Builds run in two-week cycles with a working demo at the end of each one. "
            "You get access to a staging environment from the second week onwards, so "
            "you are never waiting until the end to see progress.\n\n"
            "A typical project runs between three and five months from signature to "
            "launch. The shortest engagement we have delivered was seven weeks and the "
            "longest was eleven months.\n\n"
            "We need one person on your side who can make decisions and answer questions "
            "within a day or two. Projects that lack that person are the ones that slip."
        ),
    ),
    KnowledgeDoc(
        id="technology",
        title="What we build with",
        text=(
            "Back ends are Python, usually Django or FastAPI, with PostgreSQL. Front ends "
            "are TypeScript and React, typically Next.js. We deploy to AWS or to your own "
            "infrastructure if you have a preference.\n\n"
            "We integrate with whatever you already run. We have worked with Mandata, "
            "Paragon, Sage, Microsoft Dynamics, and a number of telematics providers "
            "including Webfleet and Samsara."
        ),
    ),
    KnowledgeDoc(
        id="out-of-scope",
        title="Work we do not take on",
        text=(
            "We do not build on WordPress, Shopify, Squarespace or similar platforms, and "
            "we do not do theme or template work.\n\n"
            "We do not do branding, logo design, or marketing copywriting, and we do not "
            "offer SEO, paid advertising or social media services.\n\n"
            "We do not build native iOS or Android applications. We do build mobile web "
            "applications that work well on a phone, which covers most field-use cases.\n\n"
            "We do not take on maintenance or support retainers for systems we did not "
            "build ourselves."
        ),
    ),
    KnowledgeDoc(
        id="availability",
        title="Current availability",
        text=(
            "Because we run one project at a time, our start dates are booked in advance. "
            "We are currently taking bookings from March, and discovery engagements can "
            "usually start sooner than a full build.\n\n"
            "We do not take on work with a deadline under four weeks. It is not a question "
            "of capacity; it is that we cannot do good work at that pace."
        ),
    ),
]

KNOWLEDGE_BY_ID = {doc.id: doc for doc in SAMPLE_KNOWLEDGE}
