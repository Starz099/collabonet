"""Routers for the company-side disputes, reviews, approvals, calendar and portfolio modules."""
from . import approval_policy, company_calendar, company_portfolio, company_reviews, dispute_evidence

routers = (dispute_evidence.router, company_reviews.router, approval_policy.router, company_calendar.router,
           company_portfolio.router)
