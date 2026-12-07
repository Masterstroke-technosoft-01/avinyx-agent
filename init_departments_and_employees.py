from app.core.database import engine, SessionLocal
from app.models.base import Base
import app.models  # Register all models (citizens, department_workers, super_admins, user_sessions)
from app.models.departments import Department, Employee
from app.models.users import User, Role, UserRole
from app.core.security import get_password_hash

DEPARTMENTS_DATA = [
    {
        "name": "Transportation",
        "code": "TRANS",
        "description": "Road maintenance, pothole patching, traffic signals, sidewalks, and pedestrian safety.",
        "head_officer_name": "Arun Verma",
        "contact_email": "dept.transport@civic.gov",
        "contact_phone": "+91 80 2297 5001",
    },
    {
        "name": "Sanitation",
        "code": "SAN",
        "description": "Solid waste management, garbage clearance, dumpster sanitization, and recycling logistics.",
        "head_officer_name": "Kavita Rao",
        "contact_email": "dept.sanitation@civic.gov",
        "contact_phone": "+91 80 2297 5002",
    },
    {
        "name": "Water Supply",
        "code": "WATER",
        "description": "Drinking water pipelines, drainage leaks, sewer lines, water pressure, and billing grievances.",
        "head_officer_name": "Siddharth Joshi",
        "contact_email": "dept.water@civic.gov",
        "contact_phone": "+91 80 2297 5003",
    },
    {
        "name": "Public Works",
        "code": "PWD",
        "description": "Civic construction, flyover joints, storm drains, foot overbridges, and municipal building repairs.",
        "head_officer_name": "R. C. Hegde",
        "contact_email": "dept.pwd@civic.gov",
        "contact_phone": "+91 80 2297 5004",
    },
    {
        "name": "Electrical & Power",
        "code": "ELEC",
        "description": "Streetlight outages, dangling high-voltage lines, transformer maintenance, and municipal grid power.",
        "head_officer_name": "N. S. Murthy",
        "contact_email": "dept.electrical@civic.gov",
        "contact_phone": "+91 80 2297 5005",
    },
    {
        "name": "Public Health",
        "code": "HEALTH",
        "description": "Pest & mosquito abatement, public hygiene audits, commercial food outlet sanitation, and vaccination.",
        "head_officer_name": "Dr. Ananya Sen",
        "contact_email": "dept.health@civic.gov",
        "contact_phone": "+91 80 2297 5006",
    },
    {
        "name": "Fire Department",
        "code": "FIRE",
        "description": "Emergency fire suppression, combustion rescue operations, smoke abatement, and hazardous fire prevention.",
        "head_officer_name": "Vikram Rathore",
        "contact_email": "dept.fire@civic.gov",
        "contact_phone": "+91 80 2297 5007",
    },
]

EMPLOYEES_DATA = [
    {
        "name": "Amit Patil",
        "dept": "Transportation",
        "email": "amit.patil@transport.civic.gov",
        "phone": "+91 98201 11223",
        "designation": "Senior Road Inspector",
        "cases": 4,
        "status": "active",
    },
    {
        "name": "Sunita Deshmukh",
        "dept": "Transportation",
        "email": "sunita.d@transport.civic.gov",
        "phone": "+91 98201 11224",
        "designation": "Asphalt Repair Crew Lead",
        "cases": 2,
        "status": "active",
    },
    {
        "name": "Ramesh Gaikwad",
        "dept": "Sanitation",
        "email": "ramesh.g@sanitation.civic.gov",
        "phone": "+91 98202 22334",
        "designation": "Waste Operations Supervisor",
        "cases": 3,
        "status": "busy",
    },
    {
        "name": "Farhan Akhtar",
        "dept": "Sanitation",
        "email": "farhan.a@sanitation.civic.gov",
        "phone": "+91 98202 22335",
        "designation": "Compactor Truck Fleet Lead",
        "cases": 1,
        "status": "active",
    },
    {
        "name": "Suresh Kulkarni",
        "dept": "Water Supply",
        "email": "suresh.k@water.civic.gov",
        "phone": "+91 98203 33445",
        "designation": "Senior Pipeline Engineer",
        "cases": 2,
        "status": "active",
    },
    {
        "name": "Vikram Shinde",
        "dept": "Water Supply",
        "email": "vikram.s@water.civic.gov",
        "phone": "+91 98203 33446",
        "designation": "Hydraulic Valve Tech",
        "cases": 1,
        "status": "active",
    },
    {
        "name": "Manjunath Rao",
        "dept": "Public Works",
        "email": "manjunath.r@pwd.civic.gov",
        "phone": "+91 98204 44556",
        "designation": "Structural & Drainage Lead",
        "cases": 3,
        "status": "active",
    },
    {
        "name": "Dinesh Kumar",
        "dept": "Electrical & Power",
        "email": "dinesh.k@power.civic.gov",
        "phone": "+91 98205 55667",
        "designation": "High Voltage Emergency Lineman",
        "cases": 4,
        "status": "busy",
    },
    {
        "name": "Priya Nair",
        "dept": "Electrical & Power",
        "email": "priya.n@power.civic.gov",
        "phone": "+91 98205 55668",
        "designation": "Substation Field Inspector",
        "cases": 1,
        "status": "active",
    },
    {
        "name": "Dr. Sneha Reddy",
        "dept": "Public Health",
        "email": "sneha.r@health.civic.gov",
        "phone": "+91 98206 66778",
        "designation": "Chief Sanitary Inspector",
        "cases": 2,
        "status": "active",
    },
]

USERS_DATA = [
    {
        "email": "superadmin@civic.gov",
        "password": "admin123",
        "phone": "+91 80 2297 0001",
        "role": "admin",
        "department": None,
    },
    {
        "email": "dept.transport@civic.gov",
        "password": "admin123",
        "phone": "+91 80 2297 5001",
        "role": "department",
        "department": "Transportation",
    },
    {
        "email": "dept.sanitation@civic.gov",
        "password": "admin123",
        "phone": "+91 80 2297 5002",
        "role": "department",
        "department": "Sanitation",
    },
    {
        "email": "dept.water@civic.gov",
        "password": "admin123",
        "phone": "+91 80 2297 5003",
        "role": "department",
        "department": "Water Supply",
    },
    {
        "email": "dept.electrical@civic.gov",
        "password": "admin123",
        "phone": "+91 80 2297 5005",
        "role": "department",
        "department": "Electrical & Power",
    },
    {
        "email": "rajesh.kumar@gmail.com",
        "password": "citizen123",
        "phone": "+91 98450 12345",
        "role": "citizen",
        "department": None,
    },
]

def init_db():
    print("Creating tables in PostgreSQL...")
    Base.metadata.create_all(bind=engine)
    print("Tables verified / created successfully!")

    db = SessionLocal()
    try:
        # 1. Seed Departments
        dept_map = {}
        for d in DEPARTMENTS_DATA:
            existing = db.query(Department).filter_by(name=d["name"]).first()
            if not existing:
                dept_obj = Department(
                    name=d["name"],
                    code=d["code"],
                    description=d["description"],
                    head_officer_name=d["head_officer_name"],
                    contact_email=d["contact_email"],
                    contact_phone=d["contact_phone"],
                )
                db.add(dept_obj)
                db.flush()
                dept_map[d["name"]] = dept_obj.id
                print(f"Created Department: {d['name']} ({d['code']})")
            else:
                dept_map[d["name"]] = existing.id

        db.commit()

        # 2. Seed Employees
        for emp in EMPLOYEES_DATA:
            dept_id = dept_map.get(emp["dept"])
            if not dept_id:
                continue
            existing_emp = db.query(Employee).filter_by(email=emp["email"]).first()
            if not existing_emp:
                emp_obj = Employee(
                    name=emp["name"],
                    email=emp["email"],
                    phone=emp["phone"],
                    designation=emp["designation"],
                    status=emp["status"],
                    assigned_cases_count=emp["cases"],
                    department_id=dept_id,
                )
                db.add(emp_obj)
                print(f"Created Employee: {emp['name']} -> {emp['dept']}")

        db.commit()

        # 3. Seed Users & Dedicated Profiles
        from app.models.users import Citizen, DepartmentWorker, SuperAdmin

        for u in USERS_DATA:
            existing_user = db.query(User).filter_by(email=u["email"]).first()
            role_obj = db.query(Role).filter_by(name=u["role"]).first()
            
            user_type_map = {
                "admin": "super_admin",
                "department": "department_worker",
                "citizen": "citizen"
            }
            u_type = user_type_map.get(u["role"], "citizen")

            if not existing_user:
                new_user = User(
                    email=u["email"],
                    hashed_password=get_password_hash(u["password"]),
                    phone_number=u["phone"],
                    department_name=u["department"],
                    user_type=u_type,
                    is_active=True,
                )
                if role_obj:
                    new_user.roles.append(role_obj)
                db.add(new_user)
                db.flush()
                target_user = new_user
                print(f"Created User: {u['email']} [{u['role']}]")
            else:
                target_user = existing_user
                target_user.user_type = u_type
                db.flush()

            # Seed Dedicated Profile according to role
            if u["role"] == "admin":
                if not db.query(SuperAdmin).filter_by(user_id=target_user.id).first():
                    admin_prof = SuperAdmin(
                        user_id=target_user.id,
                        admin_code="ADM-001",
                        full_name="Municipal Commissioner",
                        designation="Chief Executive Officer",
                        security_level="full_access",
                        can_manage_departments=True,
                        can_broadcast_alerts=True
                    )
                    db.add(admin_prof)
                    print(f"  -> Linked SuperAdmin Profile: ADM-001")
            
            elif u["role"] == "department":
                dept_id = dept_map.get(u["department"])
                if dept_id and not db.query(DepartmentWorker).filter_by(user_id=target_user.id).first():
                    dept_code = u["department"][:3].upper()
                    worker_prof = DepartmentWorker(
                        user_id=target_user.id,
                        department_id=dept_id,
                        employee_code=f"{dept_code}-OFFICER",
                        full_name=f"{u['department']} Officer-in-Charge",
                        phone_number=u["phone"],
                        designation="Departmental Head Officer",
                        status="active",
                        active_cases_count=0
                    )
                    db.add(worker_prof)
                    print(f"  -> Linked DepartmentWorker Profile: {dept_code}-OFFICER")
            
            elif u["role"] == "citizen":
                if not db.query(Citizen).filter_by(user_id=target_user.id).first():
                    citizen_prof = Citizen(
                        user_id=target_user.id,
                        full_name="Rajesh Kumar",
                        phone_number=u["phone"],
                        ward="Ward 12 - Indiranagar",
                        address="42 MG Road, Indiranagar, Bangalore",
                        total_complaints_filed=0
                    )
                    db.add(citizen_prof)
                    print(f"  -> Linked Citizen Profile: Rajesh Kumar (Ward 12)")

        db.commit()
        print("\nAll departments, employees, dedicated profiles, and users have been created and initialized in PostgreSQL!")

    finally:
        db.close()

if __name__ == "__main__":
    init_db()
