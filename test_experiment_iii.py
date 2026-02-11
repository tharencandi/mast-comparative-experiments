#!/usr/bin/env python3
"""
Test script for Experiment III period modification functionality
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from generate_mast_models import modify_periods_and_deadlines

def test_period_modification():
    """Test that period modification works correctly."""
    
    # Sample MAST model excerpt with period, deadline, and min_interarrival
    sample_text = """
Transaction (
    Type => Regular,
    Name => rp_transaction,
    External_Events => (
        (Type       => Periodic, 
         Name       => rp_event, 
         Period     => 1.000, 
         Max_Jitter => 0.000, 
         Phase      => 0.000)),
    Internal_Events => (
        (Type => Regular, 
         Name => rp_end, 
         Timing_Requirements => (
            Type => Hard_Global_Deadline, 
            Deadline => 0.500, 
            Referenced_Event => rp_event))),
    Event_Handlers => (...));

Transaction (
    Type        => Regular,
    Name        => ocp_transaction,
    External_Events => (
        (Type       => Sporadic, 
         Name       => ocp_event, 
         Min_Interarrival => 3.000)),
    Internal_Events => (
        (Type       => Regular, 
         Name       => ocp_end, 
         Timing_Requirements => (
             Type       => Hard_Global_Deadline, 
             Deadline       => 0.800, 
             Referenced_Event => ocp_event))),
    Event_Handlers => (...));
"""
    
    print("="*80)
    print("Testing Period Modification for Experiment III")
    print("="*80)
    
    # Test 1: Half the period (0.5x)
    print("\nTest 1: Scale factor = 0.5 (halve all periods)")
    modified = modify_periods_and_deadlines(sample_text, 0.5)
    
    # Check results
    assert "Period     => 0.500000," in modified, "Period not scaled correctly"
    assert "Deadline => 0.250000," in modified, "Deadline not scaled correctly"
    assert "Min_Interarrival => 1.500000" in modified, "Min_Interarrival not scaled correctly"
    print("✓ All values scaled correctly to 50%")
    
    # Test 2: Quarter the period (0.25x)
    print("\nTest 2: Scale factor = 0.25 (quarter all periods)")
    modified = modify_periods_and_deadlines(sample_text, 0.25)
    
    assert "Period     => 0.250000," in modified, "Period not scaled correctly"
    assert "Deadline => 0.125000," in modified, "Deadline not scaled correctly"
    assert "Min_Interarrival => 0.750000" in modified, "Min_Interarrival not scaled correctly"
    print("✓ All values scaled correctly to 25%")
    
    # Test 3: 10% of original (0.1x)
    print("\nTest 3: Scale factor = 0.1 (10% of original periods)")
    modified = modify_periods_and_deadlines(sample_text, 0.1)
    
    assert "Period     => 0.100000," in modified, "Period not scaled correctly"
    assert "Deadline => 0.050000," in modified, "Deadline not scaled correctly"
    assert "Min_Interarrival => 0.300000" in modified, "Min_Interarrival not scaled correctly"
    print("✓ All values scaled correctly to 10%")
    
    # Test 4: No change (1.0x)
    print("\nTest 4: Scale factor = 1.0 (no change)")
    modified = modify_periods_and_deadlines(sample_text, 1.0)
    
    assert "Period     => 1.000000," in modified, "Period should remain unchanged"
    assert "Deadline => 0.500000," in modified, "Deadline should remain unchanged"
    assert "Min_Interarrival => 3.000000" in modified, "Min_Interarrival should remain unchanged"
    print("✓ All values remain unchanged")
    
    print("\n" + "="*80)
    print("ALL TESTS PASSED!")
    print("="*80)
    print("\nThe period modification function is working correctly.")
    print("Experiment III can now be run with confidence.")
    
    return True

if __name__ == "__main__":
    try:
        test_period_modification()
        sys.exit(0)
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
