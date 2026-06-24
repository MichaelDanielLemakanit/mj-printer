import pg8000

# CHANGE THIS TO YOUR ACTUAL LOCAL POSTGRES PASSWORD (e.g., "postgres" or your custom password)
DB_PASSWORD = "2201" 

def apply_tables_only():
    print("Connecting directly to 'printshop' database...")
    try:
        # Establish connection to insert the layout tables
        conn = pg8000.connect(
            user="postgres",
            host="127.0.0.1",
            port=5432,
            database="printshop",
            password=DB_PASSWORD
        )
        cur = conn.cursor()
        
        print("Reading schema.sql file...")
        with open("schema.sql", "r") as f:
            schema_sql = f.read()
        
        print("Applying structure...")
        cur.execute(schema_sql)
        conn.commit()
        print("🎉 SUCCESS! All tables created seamlessly. Your database is 100% ready.")
        
    except Exception as e:
        if 'conn' in locals(): conn.rollback()
        print(f"❌ Error applying schema: {e}")
    finally:
        if 'cur' in locals(): cur.close()
        if 'conn' in locals(): conn.close()

if __name__ == "__main__":
    apply_tables_only()