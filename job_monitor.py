import pandas as pd
import streamlit as st
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import time
import smtplib
from email.mime.text import MIMEText
import os


# https://chat.deepseek.com/share/6pxs71t9bsrxef9wbu
class JobMonitor:
    def __init__(self):
        self.data_file = "job_tracker.csv"
        self.load_data()

    def load_data(self):
        """Load existing data or create template if file doesn't exist"""
        try:
            self.df = pd.read_csv(self.data_file)
        except FileNotFoundError:
            # Create template DataFrame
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
                ]
            )
            self.save_data()

    def save_data(self):
        """Save data to CSV"""
        self.df.to_csv(self.data_file, index=False)

    def add_company(self, company_data):
        """Add a new company to the tracker"""
        new_row = pd.DataFrame([company_data])
        self.df = pd.concat([self.df, new_row], ignore_index=True)
        self.save_data()

    def check_job_updates(self, company):
        """Check for job updates (basic implementation)"""
        url = self.df[self.df["Company"] == company]["URL"].values[0]
        if pd.isna(url) or url == "":
            return "No URL provided"

        try:
            response = requests.get(url, timeout=10)
            soup = BeautifulSoup(response.content, "html.parser")

            print(soup.prettify())  # Debug: print the HTML content

            # This is a basic example - you'll need to customize for each site
            # Look for common job listing indicators
            job_keywords = ["job", "career", "position", "opening", "vacancy"]
            text_content = soup.get_text().lower()

            job_count = sum(1 for keyword in job_keywords if keyword in text_content)

            # Update status
            current_status = self.df[self.df["Company"] == company]["Status"].values[0]
            if pd.isna(current_status):
                new_status = f"Found {job_count} potential job references"
            else:
                new_status = f"Updated: {job_count} references"

            self.df.loc[self.df["Company"] == company, "Status"] = new_status
            self.df.loc[self.df["Company"] == company, "Last_Checked"] = (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
            self.save_data()

            return new_status

        except Exception as e:
            return f"Error checking: {str(e)}"

    def send_email_alert(self, company, changes):
        """Send email notification (basic implementation)"""
        # You'll need to configure your email settings
        # This is a template - implement with your actual email service
        pass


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
            company = st.text_input("Company Name")
            industry = st.text_input("Industry")
            alumni_advocate = st.selectbox("Alumni Advocate", ["", "Y", "N"])
            motivation = st.slider("Motivation (1-5)", 1, 5, 3)
            linkedin_alumni = st.text_input("LinkedIn Alumni Contact")
            non_alumni_linkedin = st.text_input("Non-Alumni LinkedIn Contact")
            notes = st.text_area("Notes")
            url = st.text_input("Career Page URL")

            if st.form_submit_button("Add Company"):
                if company:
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
                    }
                    monitor.add_company(new_company)
                    st.success(f"Added {company} to tracker!")
                else:
                    st.error("Please enter a company name")

    # Main display area
    st.header("Company Tracker")

    # Display current data
    if not monitor.df.empty:
        # Make dataframe editable
        edited_df = st.data_editor(
            monitor.df, use_container_width=True, hide_index=True, num_rows="dynamic"
        )

        # Save edits
        if not edited_df.equals(monitor.df):
            monitor.df = edited_df
            monitor.save_data()
            st.success("Changes saved!")

        # Check for updates
        st.header("Check for Updates")
        col1, col2 = st.columns([3, 1])

        with col1:
            selected_company = st.selectbox(
                "Select company to check", options=monitor.df["Company"].tolist()
            )

        with col2:
            if st.button("Check Now", type="primary"):
                with st.spinner(f"Checking {selected_company}..."):
                    result = monitor.check_job_updates(selected_company)
                    st.info(f"**{selected_company}**: {result}")

        # Bulk check all companies
        if st.button("Check All Companies"):
            progress_bar = st.progress(0)
            status_text = st.empty()

            for i, company in enumerate(monitor.df["Company"].tolist()):
                status_text.text(f"Checking {company}...")
                monitor.check_job_updates(company)
                progress_bar.progress((i + 1) / len(monitor.df))
                time.sleep(1)  # Be respectful to servers

            status_text.text("Complete!")
            st.rerun()

    else:
        st.info(
            "No companies added yet. Use the sidebar to add your first target company."
        )

    # Statistics
    if not monitor.df.empty:
        st.sidebar.header("Statistics")
        total_companies = len(monitor.df)
        high_motivation = len(monitor.df[monitor.df["Motivation"] >= 4])
        st.sidebar.metric("Total Companies", total_companies)
        st.sidebar.metric("High Motivation (4-5)", high_motivation)


if __name__ == "__main__":
    main()
