# This script connects to a JIRA instance, runs a JQL query,
# categorizes the results, and generates a detailed PDF report.

from jira import JIRA
from resources_format import JIRA_SERVER, JIRA_USERNAME, JIRA_API_TOKEN
from configurations_format import JQL_QUERY, JQL_REOPENED, REPORT_ORDER, CATEGORY_KEYWORDS
from collections import defaultdict
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import datetime
import textwrap
from urllib.parse import quote
import sys
from jira.exceptions import JIRAError


class JIRAReportGenerator:
    """Encapsulates all logic for connecting to JIRA, processing data, and generating the report."""

    def __init__(self):
        """Initializes configuration and state variables."""
        self.jira_server = JIRA_SERVER
        self.jira_username = JIRA_USERNAME
        self.jira_api_token = JIRA_API_TOKEN
        self.jira_client = None
        self.issues = []
        self.total_issues = 0
        self.report_filename = "JIRA_Bugs_Report.pdf"

        # --- Report Data Attributes ---
        self.status_by_category = defaultdict(lambda: defaultdict(int))
        self.priority_by_category = defaultdict(lambda: defaultdict(int))
        self.creation_trend = defaultdict(int)
        self.validation_trend = defaultdict(int)
        self.overall_status_counts = defaultdict(int)
        self.overall_priority_counts = defaultdict(int)
        self.total_reopened = 0
        self.reopened_last_24h = 0

        # --- Styling Configuration (Instance attributes for methods to access) ---
        self.BG_COLOR = "#0f172a"  # Slate-900 equivalent
        self.TEXT_COLOR = "#f1f5f9"  # Slate-100 equivalent
        self.LINK_COLOR = "#3b82f6"  # Blue-500 equivalent

        # Apply global matplotlib styling once
        self._set_matplotlib_style()

    def _set_matplotlib_style(self):
        """Applies consistent styling across all charts."""
        plt.rcParams.update({
            'text.color': self.TEXT_COLOR,
            'axes.labelcolor': self.TEXT_COLOR,
            'axes.edgecolor': self.TEXT_COLOR,
            'axes.titlecolor': self.TEXT_COLOR,
            'xtick.color': self.TEXT_COLOR,
            'ytick.color': self.TEXT_COLOR,
            'legend.labelcolor': self.TEXT_COLOR,
            'figure.facecolor': self.BG_COLOR,
            'axes.facecolor': self.BG_COLOR,
            'savefig.facecolor': self.BG_COLOR,
        })

    # --- JIRA Connection and Fetching ---

    def _connect_to_jira(self):
        """Connects to the JIRA instance and initializes the client."""
        print("Connecting to JIRA...")
        try:
            self.jira_client = JIRA(server=self.jira_server,
                                    basic_auth=(self.jira_username, self.jira_api_token))
            print("Successfully connected to JIRA.")
            return True
        except JIRAError as e:  # Specific JIRA Error handling
            print(
                f"Error connecting to JIRA (Status {e.status_code}). Check JIRA_SERVER, JIRA_USERNAME, and JIRA_API_TOKEN in resources.py. Details: {e.text}")
            return False
        except Exception as e:
            print(f"An unexpected error occurred during JIRA connection: {e}")
            return False

    def _fetch_main_issues(self):
        """Fetches the main set of issues based on JQL_QUERY."""
        print(f"\nFetching main bug report data (this may take a moment)...")
        try:
            # maxResults=False retrieves all matching issues
            self.issues = self.jira_client.search_issues(JQL_QUERY, maxResults=False, expand='changelog')
            self.total_issues = len(self.issues)
            print(f"Found {self.total_issues} issues for the main report.")
            if self.total_issues == 0:
                print("No issues found for the main query. Report will contain 'No Data Available' charts.")
        except Exception as e:
            print(f"Error executing main JQL query: {e}")
            self.issues = []

    def _fetch_reopened_stats(self):
        """Fetches statistics related to reopened bugs."""
        try:
            # 1. Total Reopened
            reopened_issues_total = self.jira_client.search_issues(JQL_REOPENED, maxResults=0)
            self.total_reopened = reopened_issues_total.total
            print(f"Found {self.total_reopened} bugs currently in 'Reopened' status.")

            # 2. Reopened in Last 24h
            reopened_24h_jql = f'{JQL_REOPENED} AND status CHANGED TO Reopened DURING (startOfDay("-1"), now())'
            reopened_issues_24h = self.jira_client.search_issues(reopened_24h_jql, maxResults=0)
            self.reopened_last_24h = reopened_issues_24h.total
            print(f"Found {self.reopened_last_24h} bugs moved to 'Reopened' in the last 24 hours.")
        except Exception as e:
            print(f"Could not fetch total reopened counts: {e}")

    # --- Data Processing and Categorization ---

    def _process_issues(self):
        """Processes fetched issues to populate all charting data dictionaries."""
        if not self.issues:
            return

        seven_days_ago = datetime.date.today() - datetime.timedelta(days=7)

        for issue in self.issues:
            summary_lower = issue.fields.summary.lower()
            priority_name = issue.fields.priority.name if issue.fields.priority else "No Priority"
            status_name = issue.fields.status.name

            # 1. Categorization based on keywords
            categorized = False
            for category in REPORT_ORDER:
                if category in CATEGORY_KEYWORDS:
                    keywords = CATEGORY_KEYWORDS[category]
                    if any(keyword in summary_lower for keyword in keywords):
                        self.status_by_category[category][status_name] += 1
                        self.priority_by_category[category][priority_name] += 1
                        categorized = True
                        break
            if not categorized:
                self.status_by_category["Other"][status_name] += 1
                self.priority_by_category["Other"][priority_name] += 1

            # 2. Overall counts
            self.overall_status_counts[status_name] += 1
            self.overall_priority_counts[priority_name] += 1

            # 3. Creation Trend (Last 7 Days, Weekdays only)
            try:
                created_date = datetime.datetime.strptime(issue.fields.created.split('T')[0], '%Y-%m-%d').date()
                if created_date >= seven_days_ago and created_date.weekday() < 5:
                    self.creation_trend[created_date] += 1
            except ValueError:
                pass  # Skip issues with malformed created date

            # 4. Validation Trend (Last 7 Days, Weekdays only)
            for history in issue.changelog.histories:
                try:
                    history_datetime = datetime.datetime.strptime(history.created, '%Y-%m-%dT%H:%M:%S.%f%z')
                    history_date = history_datetime.date()
                    if history_date >= seven_days_ago and history_date.weekday() < 5:
                        for item in history.items:
                            if item.field == 'status' and item.toString == 'Validation':
                                self.validation_trend[history_date] += 1
                except ValueError:
                    pass  # Skip history entries with malformed datetime

    # --- Charting Methods (Moved inside the class, accessing self.data) ---

    def _plot_pie_chart(self, ax, data_dict, title):
        """Plots a pie chart on a given matplotlib axis with professional styling."""
        if not data_dict:
            ax.text(0.5, 0.5, 'No Data Available', ha='center', va='center', fontsize=12)
            ax.set_title(title, fontsize=14, weight='bold', pad=20)
            return
        labels = data_dict.keys()
        sizes = data_dict.values()
        wedges, texts, autotexts = ax.pie(sizes, autopct='%1.1f%%', startangle=140, textprops={'fontsize': 11})
        ax.axis('equal')
        ax.set_title(title, fontsize=14, weight='bold', pad=20)

        legend = ax.legend(wedges, labels, title="Legend", loc="center left", bbox_to_anchor=(1, 0, 0.5, 1))
        plt.setp(legend.get_texts(), color=self.TEXT_COLOR)
        plt.setp(legend.get_title(), color=self.TEXT_COLOR)

    def _plot_stacked_horizontal_bar(self, ax, data_dict, title, legend_title):
        """Plots a styled stacked horizontal bar chart."""
        if not data_dict:
            ax.text(0.5, 0.5, 'No Data Available', ha='center', va='center', fontsize=12)
            ax.set_title(title, fontsize=14, weight='bold', pad=20)
            return

        categories = REPORT_ORDER[:]
        for cat in data_dict:
            if cat not in categories: categories.append(cat)

        all_segments = sorted(list(set(seg for segs in data_dict.values() for seg in segs.keys())))
        segment_data = {segment: [data_dict.get(cat, {}).get(segment, 0) for cat in categories] for segment in
                        all_segments}

        y_pos = range(len(categories))
        left = [0] * len(categories)

        for segment, values in segment_data.items():
            ax.barh(y_pos, values, left=left, label=segment, align='center')
            left = [l + v for l, v in zip(left, values)]

        for i, category in enumerate(categories):
            total = sum(data_dict.get(category, {}).values())
            if total > 0:
                ax.text(total, i, f' {total}', va='center', fontsize=11)

        ax.set_yticks(y_pos, categories)
        ax.invert_yaxis()
        ax.set_xlabel('Number of Bugs', fontsize=12)
        ax.set_title(title, fontsize=14, weight='bold')
        legend = ax.legend(title=legend_title, bbox_to_anchor=(1.05, 1), loc='upper left')
        plt.setp(legend.get_texts(), color=self.TEXT_COLOR)
        plt.setp(legend.get_title(), color=self.TEXT_COLOR)

    def _plot_line_chart(self, ax, data_dict, title, xlabel, ylabel):
        """Plots a styled line chart for trends."""
        if not data_dict:
            ax.text(0.5, 0.5, 'No Data Available', ha='center', va='center', fontsize=12)
            ax.set_title(title, fontsize=14, weight='bold', pad=20)
            return
        sorted_keys = sorted(data_dict.keys())
        values = [data_dict[key] for key in sorted_keys]

        ax.plot(sorted_keys, values, marker='o', linestyle='-')
        ax.set_title(title, fontsize=14, weight='bold', pad=20)
        ax.set_xlabel(xlabel, fontsize=12)
        ax.set_ylabel(ylabel, fontsize=12)
        ax.grid(True, linestyle='--', alpha=0.4)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")

    # --- PDF Generation Methods ---

    def _create_chart_page(self, pdf, title, data_dict, chart_type):
        """Creates a dedicated page for a single styled chart."""
        fig, ax = plt.subplots(figsize=(11.69, 8.27))
        if chart_type == 'pie':
            self._plot_pie_chart(ax, data_dict, title)
        elif chart_type == 'line':
            xlabel = "Date"
            self._plot_line_chart(ax, data_dict, title, xlabel, "Number of Bugs")

        plt.tight_layout(rect=[0, 0.03, 1, 0.95])
        pdf.savefig(fig)
        plt.close(fig)

    def _create_detailed_density_page(self, pdf):
        """Creates a styled page with two stacked horizontal bar charts."""
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.69, 8.27))
        fig.suptitle("Bug Density by Category", fontsize=16, weight='bold')

        self._plot_stacked_horizontal_bar(ax1, self.status_by_category, "Breakdown by Status", "Status")
        self._plot_stacked_horizontal_bar(ax2, self.priority_by_category, "Breakdown by Priority", "Priority")

        plt.tight_layout(rect=[0, 0.03, 1, 0.92])
        pdf.savefig(fig)
        plt.close(fig)

    def _add_category_queries_page(self, pdf):
        """Adds styled pages with a table showing a query summary and a direct link to JIRA."""
        all_queries_data = []
        base_jql = JQL_QUERY

        # Ensure 'Other' is always the last category
        categories = [c for c in REPORT_ORDER if c != "Other"] + ["Other"]

        for category in categories:
            if category in CATEGORY_KEYWORDS:
                keywords = CATEGORY_KEYWORDS[category]
                keyword_jql_part = "AND (" + " OR ".join([f'summary ~ "{kw}"' for kw in keywords]) + ")"
                specific_jql = f'{base_jql} {keyword_jql_part} ORDER BY created DESC'
                summary_text = f"Bugs where summary contains: {', '.join(keywords[:3])}"
                if len(keywords) > 3: summary_text += "..."
            else:  # For 'Other' category
                all_keywords = [kw for kws in CATEGORY_KEYWORDS.values() for kw in kws]
                exclusion_jql_part = "AND " + " AND ".join([f'summary !~ "{kw}"' for kw in all_keywords])
                specific_jql = f"{base_jql} {exclusion_jql_part} ORDER BY created DESC"
                summary_text = "Bugs not matching any other defined category keywords."

            link = f"{self.jira_server}/issues/?jql={quote(specific_jql)}"
            all_queries_data.append([category, summary_text, link])

        rows_per_page = 12
        num_pages = (len(all_queries_data) + rows_per_page - 1) // rows_per_page

        for page_num in range(num_pages):
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            ax.axis('off')

            page_title = "Category Query Links"
            if num_pages > 1:
                page_title += f" (Page {page_num + 1}/{num_pages})"

            fig.text(0.5, 0.95, page_title, ha='center', size=16, weight='bold')

            start_row = page_num * rows_per_page
            end_row = start_row + rows_per_page
            page_data = all_queries_data[start_row:end_row]

            y_pos = 0.85
            line_height = 0.06  # Original line height
            cat_x, desc_x, link_x = 0.05, 0.25, 0.8

            fig.text(cat_x, y_pos, "Category", ha='left', size=12, weight='bold')
            fig.text(desc_x, y_pos, "Query Summary", ha='left', size=12, weight='bold')
            fig.text(link_x, y_pos, "Direct Link", ha='left', size=12, weight='bold')

            # --- HEADER SEPARATOR LINE ---
            y_pos -= (line_height / 2)
            # ax.plot([cat_x, 0.95], [y_pos, y_pos], color=self.TEXT_COLOR, linewidth=0.5) <--- REMOVED
            y_pos -= line_height
            # --- END HEADER SEPARATOR LINE ---

            for row_data in page_data:
                category, summary, link = row_data

                # Use textwrap to calculate how many lines the summary will take
                wrapped_summary = textwrap.fill(summary, width=60)
                num_summary_lines = len(wrapped_summary.split('\n'))

                # Adjust current row height based on content
                row_vertical_space = line_height * num_summary_lines

                # Check for line position relative to link text
                if num_summary_lines > 1:
                    # Anchor category and link text to the top of the multi-line summary
                    va_setting = 'top'
                    # Shift current position down by 1/2 line_height for cleaner alignment
                    y_pos -= (row_vertical_space / 2) - line_height * 0.5
                else:
                    va_setting = 'center'

                # Category (Aligned to the same height as the link)
                fig.text(cat_x, y_pos, category, ha='left', va=va_setting, size=11, weight='bold')

                # Summary (The multi-line content)
                fig.text(desc_x, y_pos, wrapped_summary, ha='left', va='top', size=9)

                # Link (Aligned to the same height as the category)
                fig.text(link_x, y_pos, "Copy link to open JQL Query", ha='left', va=va_setting, size=10, color=self.LINK_COLOR,
                         url=link)

                # Update y_pos for the next row
                y_pos -= row_vertical_space + line_height * 0.001  # Add a small buffer between rows
                # y_pos -= row_vertical_space +   # Add a small buffer between rows


            pdf.savefig(fig)
            plt.close(fig)

    def _add_reopened_summary_page(self, pdf):
        """Adds the styled final page with reopened bug stats."""
        # Add sorting to the re-opened link for consistency.
        reopened_jql_sorted = f"{JQL_REOPENED} ORDER BY created DESC"
        reopened_link = f"{self.jira_server}/issues/?jql={quote(reopened_jql_sorted)}"

        fig = plt.figure(figsize=(11.69, 8.27))
        fig.clf()
        fig.text(0.5, 0.9, 'Reopened Bug Summary', ha='center', size=16, weight='bold')

        fig.text(0.5, 0.6, f"Total Reopened Bugs (Current): {self.total_reopened}", ha='center', size=12)
        fig.text(0.5, 0.5, f"Bugs moved to Reopened in Last 24 Hours: {self.reopened_last_24h}", ha='center', size=12)
        fig.text(0.5, 0.35, "Copy link to view all reopened bugs on JIRA", ha='center', size=11, color=self.LINK_COLOR,
                 url=reopened_link)

        pdf.savefig(fig)
        plt.close(fig)

    # --- Public Method ---

    def generate_report(self):
        """The main method to run the entire report generation process."""

        # 1. Input Check
        if "[replace_with_your_project_name]" in JQL_QUERY:
            print("ERROR: Please update the placeholder [replace_with_your_project_name] in JQL_QUERY.")
            sys.exit(1)
        if "your-domain" in self.jira_server or "YOUR_API_TOKEN" in self.jira_api_token:
            print("ERROR: Please update the placeholder values in your resources.py file.")
            sys.exit(1)

        # 2. Connection
        if not self._connect_to_jira():
            sys.exit(1)

        # 3. Data Fetching
        self._fetch_main_issues()
        self._fetch_reopened_stats()

        # 4. Data Processing
        print("\nProcessing and categorizing issue data...")
        self._process_issues()

        # 5. PDF Generation
        print(f"\nGenerating PDF report: {self.report_filename}...")
        try:
            with PdfPages(self.report_filename) as pdf:
                # Page 1: Title Page
                fig = plt.figure(figsize=(11.69, 8.27))
                fig.clf()
                fig.text(0.5, 0.8, 'JIRA Bug Statistics Report', ha='center', size=18, weight='bold')
                fig.text(0.5, 0.7, f"Report of: {self.jira_username}", ha='center', size=12)

                now = datetime.datetime.now()
                fig.text(0.5, 0.65, f"Generated on: {now.strftime('%B %d, %Y at %I:%M %p')}", ha='center', size=12)

                fig.text(0.5, 0.55, f"Total Bugs Analyzed: {self.total_issues}", ha='center', size=12)

                jql_wrapped = '\n'.join(textwrap.wrap(JQL_QUERY, 80))
                fig.text(0.5, 0.4, f"JQL Query : \n{jql_wrapped}", ha='center', va='top', size=11)
                pdf.savefig(fig)
                plt.close(fig)

                # Generate summary chart pages (Accessing instance attributes directly)
                self._create_chart_page(pdf, "Overall Breakdown by Status", self.overall_status_counts, 'pie')
                self._create_chart_page(pdf, "Overall Breakdown by Priority", self.overall_priority_counts, 'pie')
                self._create_detailed_density_page(pdf)
                self._create_chart_page(pdf, "Bug Creation Trend (Last 7 Days, Weekdays Only)", self.creation_trend,
                                        'line')
                self._create_chart_page(pdf, "Bug Validation Trend (Last 7 Days, Weekdays Only)", self.validation_trend,
                                        'line')

                self._add_category_queries_page(pdf)
                self._add_reopened_summary_page(pdf)

            print(f"Report saved successfully to {self.report_filename}!")

        except Exception as e:
            print(f"An error occurred during PDF generation: {e}")


if __name__ == "__main__":
    # Ensure this script is run only if the dependencies are installed
    # and the credentials file exists.
    try:
        reporter = JIRAReportGenerator()
        reporter.generate_report()
    except NameError:
        print(
            "FATAL ERROR: JIRA credentials (JIRA_SERVER, JIRA_USERNAME, JIRA_API_TOKEN) must be defined in 'resources.py'.")
    except Exception as e:
        print(f"A critical error occurred during initialization or execution: {e}")