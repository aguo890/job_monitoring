import pandas as pd
import streamlit as st
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import time
import json
import re
from typing import List, Dict, Optional
import urllib.parse


class JobPosting:
    def __init__(
        self,
        title: str,
        link: str,
        location: str,
        department: str = "",
        date_posted: str = "couldn't find",
    ):
        self.title = title
        self.link = link
        self.location = location
        self.department = department
        self.date_posted = date_posted

    def to_dict(self):
        return {
            "title": self.title,
            "link": self.link,
            "location": self.location,
            "department": self.department,
            "date_posted": self.date_posted,
        }


class JobMonitor:
    def __init__(self):
        self.data_file = "job_tracker.csv"
        self.jobs_file = "job_postings.json"
        self.load_data()
        self.load_jobs()

    def load_data(self):
        """Load existing data or create template if file doesn't exist"""
        try:
            self.df = pd.read_csv(self.data_file)
        except FileNotFoundError:
            self.df = pd.DataFrame(
                columns=[
                    "Company",
                    "Industry",
                    "Alumni_Advocate",
                    "Motivation",
                    "Open_Positions",
                    "LinkedIn_Alumni",
                    "non_Alumni_LinkedIn",
                    "Notes",
                    "URL",
                    "Last_Checked",
                    "Status",
                    "Total_Jobs_Found",
                ]
            )
            self.save_data()

    def load_jobs(self):
        """Load job postings from JSON file"""
        try:
            with open(self.jobs_file, "r") as f:
                data = json.load(f)
                self.job_postings = {}
                for company, jobs in data.items():
                    self.job_postings[company] = [
                        JobPosting(**job) if isinstance(job, dict) else job
                        for job in jobs
                    ]
        except FileNotFoundError:
            self.job_postings = {}

    def save_data(self):
        """Save data to CSV"""
        self.df.to_csv(self.data_file, index=False)

    def save_jobs(self):
        """Save job postings to JSON file"""
        serializable_jobs = {}
        for company, jobs in self.job_postings.items():
            serializable_jobs[company] = [job.to_dict() for job in jobs]

        with open(self.jobs_file, "w") as f:
            json.dump(serializable_jobs, f, indent=2)

    def add_company(self, company_data):
        """Add a new company to the tracker"""
        new_row = pd.DataFrame([company_data])
        self.df = pd.concat([self.df, new_row], ignore_index=True)
        self.save_data()

    def parse_cisco_jobs(self, html_content) -> List[JobPosting]:
        """Parse Cisco job postings from HTML"""
        soup = BeautifulSoup(html_content, "html.parser")
        jobs = []

        job_rows = soup.find_all("tr")

        for row in job_rows:
            try:
                title_cell = row.find("td", {"data-th": "Job Title"})
                if not title_cell:
                    continue

                link_tag = title_cell.find("a")
                if not link_tag:
                    continue

                title = link_tag.get_text(strip=True)
                link = link_tag.get("href")
                if link and not link.startswith("http"):
                    link = "https://jobs.cisco.com" + link

                department = ""
                location = ""
                date_posted = "couldn't find"

                cells = row.find_all("td")
                if len(cells) >= 2:
                    department = cells[1].get_text(strip=True)
                if len(cells) >= 4:
                    location = cells[3].get_text(strip=True)

                date_pattern = r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4}\b"
                date_match = re.search(date_pattern, title, re.IGNORECASE)
                if date_match:
                    date_posted = date_match.group(0)

                jobs.append(JobPosting(title, link, location, department, date_posted))

            except Exception as e:
                continue

        return jobs[:20]

    def parse_wells_fargo_jobs(self, html_content) -> List[JobPosting]:
        """Parse Wells Fargo job postings using the specific HTML structure"""
        soup = BeautifulSoup(html_content, "html.parser")
        jobs = []

        # Find all job cards - Wells Fargo uses div with class "card card-job"
        job_cards = soup.find_all("div", class_="card card-job")

        for card in job_cards:
            try:
                # Extract job title and link from the h2 > a tag
                title_elem = card.find("h2", class_="card-title")
                if not title_elem:
                    continue

                link_elem = title_elem.find("a", class_="stretched-link")
                if not link_elem:
                    continue

                title = link_elem.get_text(strip=True)
                href = link_elem.get("href", "")
                if href and not href.startswith("http"):
                    href = "https://www.wellsfargojobs.com" + href

                # Extract location and department from job-meta list
                location = "Not specified"
                department = "Not specified"

                meta_list = card.find("ul", class_="list-inline job-meta")
                if meta_list:
                    meta_items = meta_list.find_all("li", class_="list-inline-item")

                    if len(meta_items) >= 1:
                        # First item is location (contains map-marker icon)
                        location_elem = meta_items[0]
                        # Remove the SVG icon and get just the text
                        location_svg = location_elem.find("svg")
                        if location_svg:
                            location_svg.extract()
                        location = location_elem.get_text(strip=True)

                    if len(meta_items) >= 2:
                        # Second item is department (contains briefcase icon)
                        dept_elem = meta_items[1]
                        # Remove the SVG icon and get just the text
                        dept_svg = dept_elem.find("svg")
                        if dept_svg:
                            dept_svg.extract()
                        department = dept_elem.get_text(strip=True)

                # Try to extract job ID from the data attributes for potential date lookup
                job_id = "Unknown"
                actions_div = card.find("div", class_="card-job-actions")
                if actions_div and "data-id" in actions_div.attrs:
                    job_id = actions_div["data-id"]

                # Wells Fargo doesn't show dates in the listing, so we can't extract them
                date_posted = "couldn't find"

                jobs.append(JobPosting(title, href, location, department, date_posted))

            except Exception as e:
                continue

        return jobs

    def parse_generic_jobs(self, html_content, base_url) -> List[JobPosting]:
        """Generic parser for job sites"""
        soup = BeautifulSoup(html_content, "html.parser")
        jobs = []

        selectors = [
            'a[href*="job"]',
            'a[href*="career"]',
            ".job-title",
            ".position-title",
            '[class*="job"]',
            "li a",
            "tr a",
        ]

        for selector in selectors:
            elements = soup.select(selector)
            for elem in elements[:20]:
                try:
                    title = elem.get_text(strip=True)
                    if len(title) < 10 or len(title) > 100:
                        continue

                    if any(
                        keyword in title.lower()
                        for keyword in ["login", "sign in", "home", "about", "contact"]
                    ):
                        continue

                    href = elem.get("href", "")
                    if href and not href.startswith("http"):
                        href = urllib.parse.urljoin(base_url, href)

                    if any(
                        keyword in title.lower()
                        for keyword in [
                            "intern",
                            "associate",
                            "analyst",
                            "engineer",
                            "developer",
                            "manager",
                        ]
                    ):
                        jobs.append(
                            JobPosting(
                                title, href, "Not specified", "", "couldn't find"
                            )
                        )

                except Exception:
                    continue

        return list({job.title: job for job in jobs}.values())[:10]

    def check_job_updates(self, company):
        """Check for job updates and extract postings"""
        url = self.df[self.df["Company"] == company]["URL"].values[0]
        if pd.isna(url) or url == "":
            return "No URL provided", []

        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
            }

            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()

            # Company-specific parsers
            if "cisco" in url.lower():
                jobs = self.parse_cisco_jobs(response.content)
            elif "wells fargo" in company.lower() or "wellsfargo" in url.lower():
                jobs = self.parse_wells_fargo_jobs(response.content)
            else:
                jobs = self.parse_generic_jobs(response.content, url)

            # Store jobs
            self.job_postings[company] = jobs
            self.save_jobs()

            # Update status
            status = f"Found {len(jobs)} job postings"
            self.df.loc[self.df["Company"] == company, "Status"] = status
            self.df.loc[self.df["Company"] == company, "Total_Jobs_Found"] = len(jobs)
            self.df.loc[self.df["Company"] == company, "Last_Checked"] = (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
            self.save_data()

            return status, jobs

        except Exception as e:
            return f"Error checking: {str(e)}", []


def display_job_postings(company, jobs):
    """Display job postings with dropdown for top 5 and expandable section for rest"""
    if not jobs:
        st.info("No job postings found")
        return

    st.subheader(f"Job Postings for {company}")

    # Convert jobs to list of dicts if they're JobPosting objects
    job_dicts = []
    for job in jobs:
        if hasattr(job, "to_dict"):
            job_dicts.append(job.to_dict())
        else:
            job_dicts.append(job)

    st.write(f"**Found {len(job_dicts)} postings:**")

    # Display top 5 in expandable sections
    top_5 = job_dicts[:5]
    remaining = job_dicts[5:]

    for i, job in enumerate(top_5, 1):
        with st.expander(f"{i}. {job.get('title', 'No title')}", expanded=i == 1):
            col1, col2 = st.columns([3, 1])
            with col1:
                st.write(f"**Title:** {job.get('title', 'N/A')}")
                st.write(f"**Department:** {job.get('department', 'N/A')}")
                st.write(f"**Location:** {job.get('location', 'N/A')}")
                st.write(f"**Date Posted:** {job.get('date_posted', 'couldn\'t find')}")
            with col2:
                if job.get("link"):
                    st.markdown(f"[Apply Here]({job['link']})", unsafe_allow_html=True)

    # Display remaining jobs in a collapsed section
    if remaining:
        with st.expander(f"Show all {len(remaining)} more postings", expanded=False):
            for i, job in enumerate(remaining, 6):
                st.write(f"**{i}. {job.get('title', 'No title')}**")
                st.write(f"   Department: {job.get('department', 'N/A')}")
                st.write(f"   Location: {job.get('location', 'N/A')}")
                st.write(f"   Date: {job.get('date_posted', 'couldn\'t find')}")
                if job.get("link"):
                    st.markdown(f"   [Apply]({job['link']})")
                st.write("---")


def main():
    st.set_page_config(page_title="Job Monitor", layout="wide")
    st.title("🎯 Job Posting Monitor")
    st.subheader("Track your target companies and get alerts for new positions")

    # Initialize monitor
    monitor = JobMonitor()

    # Sidebar for actions
    st.sidebar.header("Actions")

    # Add new company form
    with st.sidebar.expander("Add New Company"):
        with st.form("add_company"):
            company = st.text_input("Company Name*")
            industry = st.text_input("Industry")
            alumni_advocate = st.selectbox("Alumni Advocate", ["", "Y", "N"])
            motivation = st.slider("Motivation (1-5)", 1, 5, 3)
            linkedin_alumni = st.text_input("LinkedIn Alumni Contact")
            non_alumni_linkedin = st.text_input("Non-Alumni LinkedIn Contact")
            notes = st.text_area("Notes")
            url = st.text_input("Career Page URL*")

            if st.form_submit_button("Add Company"):
                if company and url:
                    new_company = {
                        "Company": company,
                        "Industry": industry,
                        "Alumni_Advocate": alumni_advocate,
                        "Motivation": motivation,
                        "Open_Positions": "",
                        "LinkedIn_Alumni": linkedin_alumni,
                        "non_Alumni_LinkedIn": non_alumni_linkedin,
                        "Notes": notes,
                        "URL": url,
                        "Last_Checked": "",
                        "Status": "Not checked yet",
                        "Total_Jobs_Found": 0,
                    }
                    monitor.add_company(new_company)
                    st.success(f"Added {company} to tracker!")
                    st.rerun()
                else:
                    st.error("Please enter company name and URL")

    # Main display area
    st.header("Company Tracker")

    if not monitor.df.empty:
        # Display editable table
        edited_df = st.data_editor(
            monitor.df,
            width="stretch",
            hide_index=True,
            num_rows="dynamic",
            column_config={
                "URL": st.column_config.LinkColumn(),
                "Total_Jobs_Found": st.column_config.NumberColumn(
                    help="Number of job postings found"
                ),
            },
        )

        # Save edits
        if not edited_df.equals(monitor.df):
            monitor.df = edited_df
            monitor.save_data()
            st.success("Changes saved!")
            st.rerun()

        # Job checking section
        st.header("Check for Job Postings")
        col1, col2, col3 = st.columns([2, 1, 1])

        with col1:
            selected_company = st.selectbox(
                "Select company to check", options=monitor.df["Company"].tolist()
            )

        with col2:
            if st.button("Check Jobs", type="primary"):
                with st.spinner(f"Scanning {selected_company} career page..."):
                    status, jobs = monitor.check_job_updates(selected_company)
                    if jobs:
                        st.success(f"Found {len(jobs)} job postings!")
                    else:
                        st.warning(status)

        with col3:
            if st.button("Check All Companies"):
                progress_bar = st.progress(0)
                status_text = st.empty()

                for i, company in enumerate(monitor.df["Company"].tolist()):
                    status_text.text(f"Checking {company}...")
                    monitor.check_job_updates(company)
                    progress_bar.progress((i + 1) / len(monitor.df))
                    time.sleep(3)

                status_text.text("Complete!")
                st.rerun()

        # Display job postings for selected company
        if selected_company in monitor.job_postings:
            display_job_postings(
                selected_company, monitor.job_postings[selected_company]
            )

        # Debug info
        with st.sidebar.expander("Debug Info"):
            st.write(f"Last loaded: {datetime.now().strftime('%H:%M:%S')}")
            st.write(f"Companies tracked: {len(monitor.df)}")
            if selected_company in monitor.job_postings:
                st.write(
                    f"Jobs for {selected_company}: {len(monitor.job_postings[selected_company])}"
                )

        # Statistics
        st.sidebar.header("Statistics")
        total_companies = len(monitor.df)
        high_motivation = len(monitor.df[monitor.df["Motivation"] >= 4])
        total_jobs = monitor.df["Total_Jobs_Found"].sum()

        st.sidebar.metric("Total Companies", total_companies)
        st.sidebar.metric("High Motivation (4-5)", high_motivation)
        st.sidebar.metric("Total Jobs Found", int(total_jobs))

    else:
        st.info(
            "No companies added yet. Use the sidebar to add your first target company."
        )


if __name__ == "__main__":
    main()
