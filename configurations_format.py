# The main JQL query for bug reporting. Using 'issuetype' for consistency.
JQL_QUERY = 'project = "[replace_with_your_project_name]" AND issuetype = Bug AND reporter IN (currentUser()) AND status NOT IN ("Not A Bug", Duplicate, "Cannot Reproduce")'

# The JQL query to find reopened bugs for the final summary link.
# Using 'issuetype' for consistency.
JQL_REOPENED = 'project = "[replace_with_your_project_name]" AND issuetype = Bug AND reporter IN (currentUser()) AND status = Reopened'

# The desired order for categories in the report.
REPORT_ORDER = [
    "[replace_with_the_modules_you_want_to_compare]"
]

# Keywords to categorize issues by, in the same order as REPORT_ORDER for clarity.
CATEGORY_KEYWORDS = {
    "[replace_with_the_keywords_you_want_to_include]"
    "ex: 'Home': ['keyword1', 'keyword2']"
}