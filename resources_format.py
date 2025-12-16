import os

# Configurations for the JIRA API

# Your JIRA server URL
JIRA_SERVER = "[replace_with_the_JIRA_server_URL] ex: https://xyz.atlassian.net"

# Your email address used for JIRA login
JIRA_USERNAME = os.environ.get("[replace_with_the_username]", "[replace_with_the_email]")

# Your JIRA API Token (best stored as an environment variable)
# API token can be created as follows
# Click on Profile -> Click on Account Settings -> Go to Security -> Click on either "Create API token"/ "Create API token with scopes" -> Provide details -> Click on Create
JIRA_API_TOKEN = os.environ.get("JIRA_API_TOKEN", "[replace_with_the_API_token]")
