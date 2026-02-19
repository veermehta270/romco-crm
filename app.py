from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import date, datetime
import os
import sys
import webbrowser
import threading
import traceback
from flask import abort


# Additional imports for SQLite FK enforcement and error handling
import sqlite3
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql import or_
import logging

# =====================================================
# BASE DIR HANDLING (for DB - persistent files)
# =====================================================
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

db_path = os.path.join(BASE_DIR, "romco_crm.db")

# Fix logging: Use filename and filemode properly, path to BASE_DIR for exe compatibility
log_path = os.path.join(BASE_DIR, 'crm.log')
logging.basicConfig(
    filename=log_path,
    filemode='a',  # Append mode
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s'
)

# =====================================================
# RESOURCE PATH HELPER (for bundled templates/static - read-only files)
# =====================================================
def resource_path(relative_path):
    """Get absolute path to bundled resource, works for dev and PyInstaller."""
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


app = Flask(
    __name__,
    template_folder=resource_path('templates'),
    static_folder=resource_path('static')
)


app.config["DEBUG"] = True
app.config["PROPAGATE_EXCEPTIONS"] = True
app.config["TRAP_HTTP_EXCEPTIONS"] = True


app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{db_path}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = os.environ.get('SECRET_KEY', 'dev-fallback-key')
db = SQLAlchemy(app)

# ================================
# Enable SQLite foreign keys (important for cascade behavior)
# ================================
@event.listens_for(Engine, "connect")
def enable_sqlite_fk(dbapi_connection, connection_record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

# =====================================================
# DATE PARSER (SAFE, CENTRALIZED)
# =====================================================
def parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None

# ================================
# MODELS
# ================================
class Customer(db.Model):
    __tablename__ = 'customers'

    customer_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150))  
    phone = db.Column(db.String(20))   
    country = db.Column(db.String(30))
    state = db.Column(db.String(30))
    address = db.Column(db.String(255))
    phase = db.Column(db.String(30))
    connected_through = db.Column(db.String(30))
    client_response = db.Column(db.String(1000))
    followup = db.Column(db.Date)
    num_calls = db.Column(db.Integer, default=0)
    created_at = db.Column(db.Date)
    time_stamp = db.Column(db.DateTime, default=datetime.utcnow)


class DealDoneRecord(db.Model):
    __tablename__ = 'deal_done_records'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.customer_id', ondelete='CASCADE'), nullable=False)
    product_purchase = db.Column(db.String(255), nullable=False)
    deal_done_date = db.Column(db.Date)  # Made nullable for migration compatibility
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    customer = db.relationship('Customer', backref=db.backref('deal_done_record', uselist=False, cascade='all, delete-orphan', passive_deletes=True))


class FactoryVisitRecord(db.Model):
    __tablename__ = 'factory_visit_records'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.customer_id', ondelete='CASCADE'), nullable=False)
    customer_name = db.Column(db.String(150))
    customer_phone = db.Column(db.String(50))
    visit_timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    customer = db.relationship('Customer', backref=db.backref('factory_visits', lazy='dynamic', cascade='all, delete-orphan', passive_deletes=True))

# ================================
# ROUTES
# ================================
@app.route('/')
def hello_world():
    return render_template('index.html')


@app.route('/add_customer', methods=['GET', 'POST'])
def add_customer():
    if request.method == "POST":
        form_data = request.form.to_dict()
        logging.info(f"FORM DATA RECEIVED: {form_data}")
        print("FORM DATA RECEIVED:", form_data)
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        country = request.form['country']
        state = request.form['state']
        address = request.form['address']
        phase = request.form['phase']
        connected_through = request.form['connected_through']
        client_response = request.form['client_response']

        # Safely parse dates - use today if not provided
        created_at = parse_date(request.form.get('created_at')) or date.today()

        if phase in ("Deleted", "Deal Done"):
            followup = None
        else:
            followup = parse_date(request.form.get('followup'))

        if country != "Bharat":
            state = None

        # parse num_calls safely
        try:
            num_calls = int(request.form.get('num_calls', 0))
        except (ValueError, TypeError):
            num_calls = 0

        if phase == "Deal Done":
            product_purchase = request.form.get('product_purchase', '').strip()
            if not product_purchase:
                flash("Product Purchase is required when phase is Deal Done!", "error")
                logging.warning("Missing product_purchase for Deal Done phase")
                return redirect(url_for('add_customer'))

        new_customer = Customer(
            name=name,
            email=email,
            phone=phone,
            country=country,
            state=state,
            address=address,
            phase=phase,
            connected_through=connected_through,
            client_response=client_response,
            followup=followup,
            created_at=created_at,
            num_calls=num_calls
        )

        try:
            logging.info(f"Attempting to add customer: {name} (email: {email}, phone: {phone})")
            db.session.add(new_customer)
            db.session.flush()

            if new_customer.phase == "Deal Done":
                product_purchase = request.form.get('product_purchase', '').strip()
                deal_done_date = parse_date(request.form.get('deal_done_date')) or date.today()
                
                dd = DealDoneRecord.query.filter_by(customer_id=new_customer.customer_id).first()
                if dd:
                    dd.product_purchase = product_purchase
                    dd.deal_done_date = deal_done_date
                    dd.created_at = datetime.utcnow()
                else:
                    db.session.add(DealDoneRecord(
                        customer_id=new_customer.customer_id,
                        product_purchase=product_purchase,
                        deal_done_date=deal_done_date
                    ))

            if new_customer.phase == "Factory Visit":
                db.session.add(FactoryVisitRecord(
                    customer_id=new_customer.customer_id,
                    customer_name=new_customer.name,
                    customer_phone=new_customer.phone
                ))

            db.session.commit()
            logging.info(f"Successfully added customer: {name}")
        except IntegrityError as ie:
            db.session.rollback()
            flash("Database error: maybe duplicate email or phone. Save failed.", "error")
            error_msg = f"IntegrityError in add_customer: {str(ie)}"
            logging.error(error_msg)
            print(error_msg)
            return redirect(url_for('add_customer'))
        except Exception as ex:
            db.session.rollback()
            error_msg = f"Unexpected error in add_customer: {str(ex)}"
            logging.error(error_msg)
            print(error_msg)
            flash("An unexpected error occurred. Please try again.", "error")
            return redirect(url_for('add_customer'))

        flash(f"{name} added successfully!", "success")
        return redirect(url_for('add_customer'))

    return render_template('add_customer.html')


@app.route('/search_customer', methods=['GET', 'POST'])
def search_customer():
    customers = None

    if request.method == "POST":
        phone_query = request.form.get('phone', '').strip()
        name_query = request.form.get('name', '').strip()

        query = Customer.query

        # Fix: Add null checks before filtering
        if phone_query:
            query = query.filter(
                Customer.phone.isnot(None),
                Customer.phone.like(f"{phone_query}%")
            )
        elif name_query:
            query = query.filter(
                Customer.name.isnot(None),
                Customer.name.ilike(f"%{name_query}%")
            )

        if phone_query or name_query:
            try:
                customers = query.all()
            except Exception as ex:
                error_msg = f"Error in search_customer: {str(ex)}"
                logging.error(error_msg)
                print(error_msg)
                flash("Search error. Please try again.", "error")
                customers = []

    return render_template('search_customer.html', customers=customers)


@app.route('/edit_customer/<int:customer_id>', methods=['GET', 'POST'])
def edit_customer(customer_id):
    customer = Customer.query.get_or_404(customer_id)

    if request.method == "POST":
        old_phase = customer.phase

        customer.name = request.form['name']
        customer.email = request.form['email']
        customer.phone = request.form['phone']
        customer.country = request.form['country']  
        # Only save state if country is Bharat, otherwise set to None
        if request.form['country'] == "Bharat":
            customer.state = request.form['state']
        else:
            customer.state = None
        customer.address = request.form['address']
        new_phase = request.form['phase']
        customer.connected_through = request.form['connected_through']
        customer.client_response = request.form['client_response']

        try:
            num_calls = int(request.form.get('num_calls', 0))
        except (ValueError, TypeError):
            num_calls = 0

        if new_phase == "Deal Done":
            product_purchase = request.form.get('product_purchase', '').strip()
            if not product_purchase:
                flash("Product Purchase is required when phase is Deal Done!", "error")
                return redirect(url_for('edit_customer', customer_id=customer_id))

        if old_phase != new_phase:
            customer.phase = new_phase
            customer.num_calls = 0
        else:
            if num_calls >= 3:
                customer.phase = "Deleted"
                customer.num_calls = num_calls
            else:
                customer.phase = new_phase
                customer.num_calls = num_calls

        if customer.phase in ("Deleted", "Deal Done"):
            customer.followup = None
        else:
            customer.followup = parse_date(request.form.get('followup'))

        # Safely update created_at - keep existing if parse fails
        new_created_at = parse_date(request.form.get('created_at'))
        if new_created_at:
            customer.created_at = new_created_at
        elif not customer.created_at:
            customer.created_at = date.today()

        try:
            if customer.phase == "Deal Done":
                product_purchase = request.form.get('product_purchase', '').strip()
                deal_done_date = parse_date(request.form.get('deal_done_date')) or date.today()
                
                dd = DealDoneRecord.query.filter_by(customer_id=customer.customer_id).first()
                if dd:
                    dd.product_purchase = product_purchase
                    dd.deal_done_date = deal_done_date
                    dd.created_at = datetime.utcnow()
                else:
                    db.session.add(DealDoneRecord(
                        customer_id=customer.customer_id,
                        product_purchase=product_purchase,
                        deal_done_date=deal_done_date
                    ))
            else:
                dd = DealDoneRecord.query.filter_by(customer_id=customer.customer_id).first()
                if dd:
                    db.session.delete(dd)

            if customer.phase == "Factory Visit":
                db.session.add(FactoryVisitRecord(
                    customer_id=customer.customer_id,
                    customer_name=customer.name,
                    customer_phone=customer.phone
                ))

            db.session.commit()
        except IntegrityError as ie:
            db.session.rollback()
            flash("Database error: maybe duplicate email or phone. Update failed.", "error")
            error_msg = f"IntegrityError in edit_customer: {str(ie)}"
            logging.error(error_msg)
            print(error_msg)
            return redirect(url_for('edit_customer', customer_id=customer_id))
        except Exception as ex:
            db.session.rollback()
            error_msg = f"Unexpected error in edit_customer: {str(ex)}"
            logging.error(error_msg)
            print(error_msg)
            flash("An unexpected error occurred. Please try again.", "error")
            return redirect(url_for('edit_customer', customer_id=customer_id))

        return redirect(url_for('search_customer'))

    return render_template('edit_customer.html', customer=customer)


@app.route('/todo', methods=['GET'])
def todo():
    from datetime import timedelta

    filter_type = request.args.get('filter', 'default')
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')

    today = date.today()

    if filter_type == 'today':
        start_date = today
        end_date = today
    elif filter_type == '3days':
        start_date = today
        end_date = today + timedelta(days=2)
    elif filter_type == 'week':
        start_date = today
        end_date = today + timedelta(days=6)
    elif filter_type == 'expired':
        start_date = date(2000, 1, 1)
        end_date = today - timedelta(days=1)
    elif filter_type == 'custom':
        start_date = parse_date(start_date_str)
        end_date = parse_date(end_date_str)
        if not start_date or not end_date:
            start_date = today
            end_date = today + timedelta(days=2)
    else:
        start_date = today
        end_date = today + timedelta(days=2)

    all_customers = Customer.query.filter(
        Customer.followup.isnot(None),
        Customer.followup >= start_date,
        Customer.followup <= end_date,
        Customer.phase.notin_(['Deleted', 'Deal Done'])
    ).order_by(Customer.followup).all()

    phase2_customers = [c for c in all_customers if c.phase == 'Phase 2']
    other_customers = [c for c in all_customers if c.phase != 'Phase 2']

    return render_template(
        'todo.html',
        phase2_customers=phase2_customers,
        other_customers=other_customers,
        filter_type=filter_type,
        start_date=start_date,
        end_date=end_date
    )


@app.route('/analytics')
def analytics():
    from datetime import timedelta
    from sqlalchemy import func, extract

    filter_range = request.args.get('range', 'all')
    active_tab = request.args.get('tab', 'dashboard')
    
    # Factory Visits Filters
    fv_start_date = request.args.get('fv_start')
    fv_end_date = request.args.get('fv_end')
    fv_state = request.args.get('fv_state', 'all')
    fv_connected = request.args.get('fv_connected', 'all')
    
    # Deal Done Filters
    dd_start_date = request.args.get('dd_start')
    dd_end_date = request.args.get('dd_end')
    dd_state = request.args.get('dd_state', 'all')
    dd_connected = request.args.get('dd_connected', 'all')

    today = date.today()

    # -----------------------------
    # RANGE FILTER FOR DASHBOARD
    # -----------------------------
    if filter_range == '1month':
        start_date = today - timedelta(days=30)
    elif filter_range == '3months':
        start_date = today - timedelta(days=90)
    elif filter_range == '6months':
        start_date = today - timedelta(days=180)
    elif filter_range == '1year':
        start_date = today - timedelta(days=365)
    else:
        start_date = date(2000, 1, 1)

    # -----------------------------
    # FACTORY VISITS WITH FILTERS
    # -----------------------------
    fv_query = db.session.query(FactoryVisitRecord).join(Customer)
    
    # Date filter
    if fv_start_date and fv_end_date:
        fv_start = datetime.strptime(fv_start_date, '%Y-%m-%d').date()
        fv_end = datetime.strptime(fv_end_date, '%Y-%m-%d').date()
        fv_query = fv_query.filter(
            FactoryVisitRecord.visit_timestamp >= datetime.combine(fv_start, datetime.min.time()),
            FactoryVisitRecord.visit_timestamp <= datetime.combine(fv_end, datetime.max.time())
        )
    
    # State filter
    if fv_state != 'all':
        fv_query = fv_query.filter(Customer.state == fv_state)
    
    # Connected Through filter
    if fv_connected != 'all':
        fv_query = fv_query.filter(Customer.connected_through == fv_connected)
    
    factory_visits = fv_query.order_by(FactoryVisitRecord.visit_timestamp.desc()).all()

    # -----------------------------
    # DEAL DONE RECORDS WITH FILTERS
    # -----------------------------
    dd_query = db.session.query(DealDoneRecord).join(Customer)
    
    # Date filter - only apply if deal_done_date is not None
    if dd_start_date and dd_end_date:
        dd_start = datetime.strptime(dd_start_date, '%Y-%m-%d').date()
        dd_end = datetime.strptime(dd_end_date, '%Y-%m-%d').date()
        dd_query = dd_query.filter(
            DealDoneRecord.deal_done_date.isnot(None),
            DealDoneRecord.deal_done_date >= dd_start,
            DealDoneRecord.deal_done_date <= dd_end
        )
    
    # State filter
    if dd_state != 'all':
        dd_query = dd_query.filter(Customer.state == dd_state)
    
    # Connected Through filter
    if dd_connected != 'all':
        dd_query = dd_query.filter(Customer.connected_through == dd_connected)
    
    deal_done_records = dd_query.order_by(DealDoneRecord.created_at.desc()).all()

    # Get unique states and connected_through for filters
    all_states = db.session.query(Customer.state).distinct().filter(Customer.state.isnot(None)).all()
    states_list = sorted([s[0] for s in all_states])
    
    all_connected = db.session.query(Customer.connected_through).distinct().filter(Customer.connected_through.isnot(None)).all()
    connected_list = sorted([c[0] for c in all_connected])

    # -----------------------------
    # STATE WISE (BHARAT)
    # -----------------------------
    states_query = (
        db.session.query(
            Customer.state,
            func.count(Customer.customer_id).label('count')
        )
        .filter(
            Customer.country == 'Bharat',
            Customer.phase != 'Deleted',
            or_(Customer.created_at >= start_date, Customer.created_at.is_(None))
        )
        .group_by(Customer.state)
        .all()
    )

    states_data = [[row[0], row[1]] for row in states_query]

    # -----------------------------
    # OTHER COUNTRIES COUNT
    # -----------------------------
    other_countries_count = (
        db.session.query(func.count(Customer.customer_id))
        .filter(
            Customer.country != 'Bharat',
            Customer.phase != 'Deleted',
            or_(Customer.created_at >= start_date, Customer.created_at.is_(None))
        )
        .scalar()
    ) or 0

    # -----------------------------
    # CONNECTED THROUGH
    # -----------------------------
    connected_query = (
        db.session.query(
            Customer.connected_through,
            func.count(Customer.customer_id).label('count')
        )
        .filter(
            Customer.phase != 'Deleted',
            or_(Customer.created_at >= start_date, Customer.created_at.is_(None))
        )
        .group_by(Customer.connected_through)
        .all()
    )

    connected_data = [[row[0], row[1]] for row in connected_query]

    # -----------------------------
    # PHASE DISTRIBUTION (EXCLUDE DELETED)
    # -----------------------------
    phase_query = (
        db.session.query(
            Customer.phase,
            func.count(Customer.customer_id).label('count')
        )
        .filter(
            Customer.phase != 'Deleted',
            or_(Customer.created_at >= start_date, Customer.created_at.is_(None))
        )
        .group_by(Customer.phase)
        .all()
    )

    phase_data = [[row[0], row[1]] for row in phase_query]

    # -----------------------------
    # MONTHLY TREND (LAST 1 YEAR)
    # -----------------------------
    monthly_query = (
        db.session.query(
            extract('year', Customer.created_at).label('year'),
            extract('month', Customer.created_at).label('month'),
            func.count(Customer.customer_id).label('count')
        )
        .filter(
            Customer.created_at >= today - timedelta(days=365),
            Customer.phase != 'Deleted'
        )
        .group_by('year', 'month')
        .order_by('year', 'month')
        .all()
    )

    monthly_data = [[int(row[0]), int(row[1]), row[2]] for row in monthly_query]

    # -----------------------------
    # TOP STATES
    # -----------------------------
    top_states = (
        db.session.query(
            Customer.state,
            func.count(Customer.customer_id).label('count')
        )
        .filter(
            Customer.country == 'Bharat',
            Customer.phase != 'Deleted',
            or_(Customer.created_at >= start_date, Customer.created_at.is_(None))
        )
        .group_by(Customer.state)
        .order_by(func.count(Customer.customer_id).desc())
        .limit(5)
        .all()
    )

    # -----------------------------
    # BEST SOURCES
    # -----------------------------
    best_sources = (
        db.session.query(
            Customer.connected_through,
            func.count(Customer.customer_id).label('count')
        )
        .filter(
            Customer.phase != 'Deleted',
            or_(Customer.created_at >= start_date, Customer.created_at.is_(None))
        )
        .group_by(Customer.connected_through)
        .order_by(func.count(Customer.customer_id).desc())
        .all()
    )

    return render_template(
        'analytics.html',
        factory_visits=factory_visits,
        deal_done_records=deal_done_records,
        states_data=states_data,
        other_countries_count=other_countries_count,
        connected_data=connected_data,
        phase_data=phase_data,
        monthly_data=monthly_data,
        top_states=top_states,
        best_sources=best_sources,
        filter_range=filter_range,
        active_tab=active_tab,
        states_list=states_list,
        connected_list=connected_list,
        fv_start_date=fv_start_date,
        fv_end_date=fv_end_date,
        fv_state=fv_state,
        fv_connected=fv_connected,
        dd_start_date=dd_start_date,
        dd_end_date=dd_end_date,
        dd_state=dd_state,
        dd_connected=dd_connected
    )


@app.route('/edit_factory_visit/<int:visit_id>', methods=['GET', 'POST'])
def edit_factory_visit(visit_id):
    visit = FactoryVisitRecord.query.get_or_404(visit_id)

    if request.method == 'POST':
        visit.customer_name = request.form.get('customer_name')
        visit.customer_phone = request.form.get('customer_phone')

        # Parse datetime safely
        try:
            visit.visit_timestamp = datetime.strptime(
                request.form.get('visit_date'),
                '%Y-%m-%dT%H:%M'
            )
        except Exception as ex:
            logging.error(f"Error parsing visit_date: {str(ex)}")
            flash("Invalid date format. Please try again.", "error")
            return redirect(url_for('edit_factory_visit', visit_id=visit_id))

        # Commit safely
        try:
            db.session.commit()
        except Exception as ex:
            db.session.rollback()
            logging.error(f"Error updating factory visit: {str(ex)}")
            raise

        return redirect(url_for('analytics'))

    return render_template('edit_factory_visit.html', visit=visit)



@app.route('/edit_deal_done/<int:deal_id>', methods=['GET', 'POST'])
def edit_deal_done(deal_id):
    deal = DealDoneRecord.query.get_or_404(deal_id)

    if request.method == 'POST':
        product_purchase = request.form.get('product_purchase', '').strip()
        if not product_purchase:
            flash("Product Purchase is required!", "error")
            return redirect(url_for('edit_deal_done', deal_id=deal_id))

        deal.product_purchase = product_purchase
        deal.deal_done_date = parse_date(request.form.get('deal_done_date')) or deal.deal_done_date
        
        try:
            db.session.commit()
        except Exception as ex:
            db.session.rollback()
            error_msg = f"Error updating deal_done: {str(ex)}"
            logging.error(error_msg)
            print(error_msg)
            raise
        return redirect(url_for('analytics'))

    return render_template('edit_deal_done.html', deal=deal)


@app.route('/masterlist')
def masterlist():
    try:
        filter_phase = request.args.get('phase', 'all')
        filter_state = request.args.get('state', 'all')
        filter_connected = request.args.get('connected', 'all')

        query = Customer.query

        if filter_phase != 'all':
            query = query.filter(Customer.phase == filter_phase)

        if filter_state != 'all':
            query = query.filter(Customer.state == filter_state)

        if filter_connected != 'all':
            query = query.filter(Customer.connected_through == filter_connected)

        from sqlalchemy import case

        customers = query.order_by(
            case(
                (Customer.created_at.is_(None), 1),
                else_=0
            ),
            Customer.created_at.desc()
        ).all()

        all_phases = db.session.query(Customer.phase).distinct().filter(
            Customer.phase.isnot(None)
        ).all()
        phases_list = sorted([p[0] for p in all_phases])

        all_states = db.session.query(Customer.state).distinct().filter(
            Customer.state.isnot(None)
        ).all()
        states_list = sorted([s[0] for s in all_states])

        all_connected = db.session.query(Customer.connected_through).distinct().filter(
            Customer.connected_through.isnot(None)
        ).all()
        connected_list = sorted([c[0] for c in all_connected])

        # Attempt to render the template
        return render_template(
            'masterlist.html',
            customers=customers,
            phases_list=phases_list,
            states_list=states_list,
            connected_list=connected_list,
            filter_phase=filter_phase,
            filter_state=filter_state,
            filter_connected=filter_connected
        )

    except Exception as e:
        # 1. Print the error to your terminal/console
        print("\n" + "!"*30)
        print("MASTERLIST ROUTE CRASHED")
        print(traceback.format_exc())
        print("!"*30 + "\n")

        # 2. Return the full traceback to the browser window
        error_details = traceback.format_exc()
        return f"""
        <html>
            <body style="font-family: monospace; background: #222; color: #ff5555; padding: 20px;">
                <h1>⚠️ Master List Error</h1>
                <pre style="background: #333; padding: 15px; border-radius: 5px; overflow-x: auto;">{error_details}</pre>
            </body>
        </html>
        """, 500



@app.route('/delete_factory_visit/<int:visit_id>', methods=['POST'])
def delete_factory_visit(visit_id):
    visit = FactoryVisitRecord.query.get_or_404(visit_id)
    db.session.delete(visit)
    db.session.commit()
    return redirect(url_for('analytics'))


@app.route('/delete_customer/<int:customer_id>', methods=['POST'])
def delete_customer(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    
    try:
        # Manually delete related records first (belt and suspenders approach)
        DealDoneRecord.query.filter_by(customer_id=customer_id).delete()
        FactoryVisitRecord.query.filter_by(customer_id=customer_id).delete()
        
        # Now delete the customer
        db.session.delete(customer)
        db.session.commit()
        flash(f"Customer {customer.name} deleted successfully!", "success")
    except Exception as ex:
        db.session.rollback()
        error_msg = f"Error deleting customer: {str(ex)}"
        logging.error(error_msg)
        print(error_msg)
        flash("Error deleting customer. Please try again.", "error")
        # Don't raise - just redirect with error message

    phase_filter = request.args.get('phase', 'all')
    state_filter = request.args.get('state', 'all')
    connected_filter = request.args.get('connected', 'all')

    return redirect(url_for('masterlist', phase=phase_filter, state=state_filter, connected=connected_filter))



@app.errorhandler(Exception)
def handle_exception(e):
    tb = traceback.format_exc()

    print("\n" + "="*80)
    print("🔥 UNHANDLED EXCEPTION 🔥")
    print(tb)
    print("="*80 + "\n")

    logging.error("UNHANDLED EXCEPTION")
    logging.error(tb)

    # Show traceback in browser ONLY in debug
    if app.debug:
        return f"""
        <h1>Unhandled Exception</h1>
        <pre>{tb}</pre>
        """, 500

    return "Internal Server Error", 500


def open_browser():
    import time
    time.sleep(1.5)
    webbrowser.open_new('http://127.0.0.1:5000')


if __name__ == "__main__":
    app.config["DEBUG"] = True

    with app.app_context():
        db.create_all()

    threading.Thread(target=open_browser).start()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
        use_reloader=False
    )
