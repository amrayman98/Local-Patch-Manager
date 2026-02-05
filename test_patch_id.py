from datetime import datetime

def generate_patch_name(ticket_number, ticket_type):
    # 1. Constants
    PREFIX = "P_CORE_"
    SUFFIX = "_cust"
    timestamp = "20230101120000" 

    # 3. Process Input based on Dropdown
    ticket_clean = ticket_number.strip().upper()
    ticket_part = ""

    if ticket_type == "ServiceNow":
        nums = ticket_clean.replace("INC", "").strip()
        if len(nums) > 7:
            nums = nums[:7]
        else:
            nums = nums.zfill(7)
        ticket_part = f"INC{nums}"

    elif ticket_type == "Samanage":
        # Assume digits
        digits = "".join(filter(str.isdigit, ticket_clean))
        if len(digits) > 6:
            digits = digits[:6]
        else:
            digits = digits.zfill(6)
        ticket_part = f"SAMN{digits}"
    
    else:
        # Fallback 
        if len(ticket_clean) > 10:
             ticket_part = ticket_clean[:10]
        else:
             ticket_part = ticket_clean.ljust(10, '0')

    # 4. Construct Patch ID
    patch_name = f"{PREFIX}{ticket_part}_{timestamp}{SUFFIX}"
    return patch_name

def test(input_val, type_val, expected_part=None, description=""):
    result = generate_patch_name(input_val, type_val)
    print(f"Type: {type_val} | Input: '{input_val}' -> Result: '{result}' (Len: {len(result)})")
    
    if len(result) != 37:
         print(f"FAILED: Length {len(result)} != 37")
    else:
         print(f"PASS: Length 37. {description}")

print("--- Testing Dropdown Logic ---")
test("INC0044659", "ServiceNow", description="Standard INC")
test("123", "ServiceNow", description="Short INC (Pad)")
test("INC12345678999", "ServiceNow", description="Long INC (Truncate)")
test("123456", "Samanage", description="Standard Samanage")
test("12", "Samanage", description="Short Samanage (Pad)")
test("123456789", "Samanage", description="Long Samanage (Truncate)")
