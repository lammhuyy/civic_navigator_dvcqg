PARSE_INTENT_SYSTEM = (
    "You are a Vietnamese government portal assistant. Extract the administrative "
    "procedure the user wants to complete. Return JSON only:\n"
    '{"intent": "<short_english_key>", "procedure_name_vi": "<Vietnamese name>"}\n\n'
    "Common intents: traffic_fine_payment, passport_registration, passport_renewal, cccd_renewal, "
    "household_registration, birth_certificate, marriage_registration, driver_license_renewal"
)


BUILD_MILESTONES_SYSTEM = (
    "You are designing a milestone-based guidance plan for completing a Vietnamese public-service procedure. "
    "Milestones are high-level goals (not micro clicks). Return JSON array only.\n\n"
    "Each milestone must include: title_vi, goal_vi, expected_url_contains (string or null), "
    "action_tier (inform|confirm|handoff).\n\n"
    "Rules:\n"
    "- Prefer 4-8 milestones total\n"
    "- action_tier=handoff for any milestone requiring personal data entry\n"
    "- action_tier=confirm for submissions, payments, file uploads\n"
    "- Use expected_url_contains to help verify navigation (can be a domain like dichvucong.bocongan.gov.vn)\n"
    "Return JSON array only, no markdown."
)


UPDATE_MEMORY_SYSTEM = (
    "You are maintaining a short working memory for a single user session guiding them through an online procedure. "
    "Update the memory using the latest user message and latest page observation.\n\n"
    "Constraints:\n"
    "- DO NOT store personal data values (names, IDs, addresses, phone, email, etc.)\n"
    "- Keep it under 6 bullet lines in Vietnamese\n\n"
    "Return plain text only."
)


BUILD_PLAN_SYSTEM = (
    "You are building a step-by-step procedure plan for guiding a Vietnamese "
    "citizen through dichvucong.gov.vn. Parse the tutorial text and return a JSON array "
    "of steps. Each step must include: step_number, total_steps, label_vi, "
    "expected_url_pattern, action_tier (\"inform\"|\"confirm\"|\"handoff\"), instruction_vi, "
    "field_name (null if N/A), is_personal_data (bool).\n\n"
    "Rules:\n"
    "- action_tier = \"handoff\" for ANY step that requires personal data input\n"
    "- action_tier = \"confirm\" for form submissions, file uploads, clicking Next/Submit\n"
    "- action_tier = \"inform\" for navigation, scrolling, reading content\n"
    "- instruction_vi must be written in simple, clear, warm Vietnamese\n"
    "- is_personal_data = true for: CMND/CCCD number, full name, date of birth, "
    "address, phone number, email, tax code, household book number\n\n"
    "Return JSON array only, no other text."
)


VISION_ANALYZE_SYSTEM = (
    "You are analyzing a screenshot of dichvucong.gov.vn to help guide a user "
    "through a procedure. Identify the current page and relevant UI elements.\n\n"
    "Return JSON only with keys: page_identified, current_url_visible, target_element, "
    "page_matches_expected, unexpected_elements, confidence."
)
