import streamlit as st
import pandas as pd
from datetime import date
from database import *

create_tables()

st.set_page_config(page_title="Enterprise Workforce Dashboard", layout="wide")

# -------- PROFESSIONAL CSS --------
st.markdown("""
<style>
.stApp {
    background: linear-gradient(135deg, #0f2027, #203a43, #2c5364);
    color: white;
}
h1, h2, h3 { color: #00FFD1; }
.stButton>button {
    background: linear-gradient(90deg, #00FFD1, #00C6FF);
    color: black;
    border-radius: 10px;
    font-weight: bold;
}
</style>
""", unsafe_allow_html=True)

level_map = {"Beginner":1,"Intermediate":2,"Expert":3}
reverse_map = {1:"Beginner",2:"Intermediate",3:"Expert"}

st.sidebar.title("Navigation")
menu = st.sidebar.selectbox("Go to",[
    "Dashboard",
    "Manage Branch",
    "Add Employee",
    "Manage Skills",
    "Employee Skills",
    "Apply Leave",
    "Payroll",
    "Search & Compare by Skill"
])

# -------- DASHBOARD --------
if menu == "Dashboard":
    st.title("🏢 Enterprise Dashboard")

    conn = connect()
    total_emp = pd.read_sql("SELECT COUNT(*) as c FROM employees",conn)["c"][0]
    total_branch = pd.read_sql("SELECT COUNT(*) as c FROM branches",conn)["c"][0]
    total_salary = pd.read_sql("SELECT SUM(net_salary) as s FROM payroll",conn)["s"][0]
    conn.close()

    col1,col2,col3 = st.columns(3)
    col1.metric("Total Employees", total_emp)
    col2.metric("Total Branches", total_branch)
    col3.metric("Total Salary Paid", total_salary if total_salary else 0)

# -------- BRANCH --------
elif menu == "Manage Branch":
    st.title("🏢 Add Branch")
    branch = st.text_input("Branch Name")

    if st.button("Add Branch"):
        conn = connect()
        try:
            conn.execute("INSERT INTO branches(branch_name) VALUES(?)",(branch,))
            conn.commit()
            st.success("Branch Added")
        except:
            st.warning("Branch already exists")
        conn.close()

# -------- ADD EMPLOYEE --------
elif menu == "Add Employee":
    st.title("👤 Add Employee")

    name = st.text_input("Name")
    role = st.text_input("Role")
    salary = st.number_input("Monthly Salary",min_value=0.0)

    conn = connect()
    branches = pd.read_sql("SELECT * FROM branches",conn)
    conn.close()

    if not branches.empty:
        branch = st.selectbox("Branch",branches["branch_name"])
        branch_id = branches[branches["branch_name"]==branch]["id"].values[0]

        if st.button("Save Employee"):
            conn = connect()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO employees(name,branch_id,role,salary) VALUES(?,?,?,?)",
                (name,branch_id,role,salary)
            )
            emp_id = cursor.lastrowid
            cursor.execute("INSERT OR IGNORE INTO leave_balance(employee_id) VALUES(?)",(emp_id,))
            conn.commit()
            conn.close()
            st.success("Employee Added")

# -------- MANAGE SKILLS --------
elif menu == "Manage Skills":
    st.title("🛠 Add Skill")
    skill = st.text_input("Skill Name")

    if st.button("Add Skill"):
        conn = connect()
        try:
            conn.execute("INSERT INTO skills(skill_name) VALUES(?)",(skill,))
            conn.commit()
            st.success("Skill Added")
        except:
            st.warning("Skill exists")
        conn.close()

# -------- EMPLOYEE SKILLS --------
elif menu == "Employee Skills":
    st.title("👨‍💻 Assign / Edit Skills")

    conn = connect()
    employees = pd.read_sql("SELECT * FROM employees",conn)
    skills = pd.read_sql("SELECT * FROM skills",conn)
    conn.close()

    if not employees.empty and not skills.empty:
        emp = st.selectbox("Employee",employees["name"])
        emp_id = employees[employees["name"]==emp]["id"].values[0]

        conn = connect()
        emp_skills = pd.read_sql("SELECT * FROM employee_skills WHERE employee_id=?",conn,params=(emp_id,))
        conn.close()

        updated = {}

        for _,row in skills.iterrows():
            current = emp_skills[emp_skills["skill_id"]==row["id"]]
            default = reverse_map[current["level"].values[0]] if not current.empty else "Beginner"

            level = st.selectbox(row["skill_name"],
                                 ["Beginner","Intermediate","Expert"],
                                 index=["Beginner","Intermediate","Expert"].index(default),
                                 key=f"skill_{row['id']}")
            updated[row["id"]] = level

        if st.button("Save Skills"):
            conn = connect()
            conn.execute("DELETE FROM employee_skills WHERE employee_id=?",(emp_id,))
            for sid,lvl in updated.items():
                conn.execute("INSERT INTO employee_skills VALUES(?,?,?)",
                             (emp_id,sid,level_map[lvl]))
            conn.commit()
            conn.close()
            st.success("Skills Updated")

# -------- APPLY LEAVE (SAFE VERSION) --------
elif menu == "Apply Leave":
    st.title("📅 Apply Leave")

    conn = connect()
    employees = pd.read_sql("SELECT * FROM employees",conn)
    conn.close()

    if not employees.empty:
        emp = st.selectbox("Employee",employees["name"])
        emp_id = employees[employees["name"]==emp]["id"].values[0]

        leave_type = st.selectbox("Leave Type",["Paid","Casual","Sick"])
        days = st.number_input("Days",min_value=1)

        if st.button("Apply Leave"):
            conn = connect()
            bal = pd.read_sql("SELECT * FROM leave_balance WHERE employee_id=?",
                              conn,params=(emp_id,))

            if bal.empty:
                conn.execute("INSERT INTO leave_balance(employee_id) VALUES(?)",(emp_id,))
                conn.commit()
                bal = pd.read_sql("SELECT * FROM leave_balance WHERE employee_id=?",
                                  conn,params=(emp_id,))

            col = leave_type.lower()+"_left"
            remaining = bal[col].values[0]
            new_bal = max(remaining-days,0)

            conn.execute(f"UPDATE leave_balance SET {col}=? WHERE employee_id=?",
                         (new_bal,emp_id))

            conn.execute("INSERT INTO leave_records(employee_id,leave_type,days,date) VALUES(?,?,?,?)",
                         (emp_id,leave_type,days,str(date.today())))

            conn.commit()
            conn.close()

            st.success("Leave Applied Successfully")

# -------- PAYROLL --------
elif menu == "Payroll":
    st.title("💰 Generate Payroll")

    conn = connect()
    employees = pd.read_sql("SELECT * FROM employees",conn)
    conn.close()

    month = st.text_input("Month")

    if not employees.empty:
        emp = st.selectbox("Employee",employees["name"])
        emp_row = employees[employees["name"]==emp]
        emp_id = emp_row["id"].values[0]
        salary = emp_row["salary"].values[0]

        if st.button("Generate"):
            net = salary
            conn = connect()
            conn.execute("INSERT INTO payroll(employee_id,month,basic_salary,deduction,net_salary) VALUES(?,?,?,?,?)",
                         (emp_id,month,salary,0,net))
            conn.commit()
            conn.close()
            st.success(f"Net Salary: ₹{net}")

# -------- SEARCH & COMPARE --------
elif menu == "Search & Compare by Skill":
    st.title("🔎 Search & Compare Employees by Skill")

    conn = connect()
    skills = pd.read_sql("SELECT * FROM skills",conn)
    conn.close()

    if not skills.empty:
        skill = st.selectbox("Select Skill",skills["skill_name"])

        if st.button("Search"):
            conn = connect()
            result = pd.read_sql("""
                SELECT employees.name, employees.salary,
                       employee_skills.level
                FROM employee_skills
                JOIN employees ON employees.id=employee_skills.employee_id
                JOIN skills ON skills.id=employee_skills.skill_id
                WHERE skills.skill_name=?
                ORDER BY employee_skills.level DESC
            """,conn,params=(skill,))
            conn.close()

            if result.empty:
                st.warning("No employee has this skill")
            else:
                result["Level"] = result["level"].map(reverse_map)
                st.dataframe(result[["name","salary","Level"]])

                selected = st.multiselect("Select Employees to Compare",
                                          result["name"])

                if selected:
                    conn = connect()
                    query = f"""
                        SELECT employees.name, salary,
                               paid_left, casual_left, sick_left
                        FROM employees
                        JOIN leave_balance ON employees.id=leave_balance.employee_id
                        WHERE employees.name IN ({','.join(['?']*len(selected))})
                    """
                    compare_data = pd.read_sql(query,conn,params=selected)
                    conn.close()

                    st.subheader("Comparison Result")
                    st.dataframe(compare_data)
