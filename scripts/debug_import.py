
import sys
import os

sys.path.append(os.path.join(os.getcwd(), "src"))

try:
    import inspoflow_v1
    print(f"inspoflow_v1 imported from: {inspoflow_v1.__file__}")
    
    import inspoflow_v1.core
    print(f"inspoflow_v1.core imported from: {inspoflow_v1.core.__file__}")
    
    from inspoflow_v1.api import routes
    print(f"routes imported from: {routes.__file__}")
    
except ImportError as e:
    print(f"ImportError: {e}")
except Exception as e:
    print(f"Error: {e}")
