########################################
# Cartridge bus I/O timing (physical GBA cartridge)
########################################
# Only included in GBA core builds (see CORE_FILES in build_core.py): the register names
# don't exist in other cores, and XDC files can't contain conditionals.
#
# These paths are otherwise unconstrained, so placement decides whether a
# slow physical flashcart meets its read/write window. Keep them short.
set_max_delay 5.0 -datapath_only -from [get_ports {cart_bank0[*] cart_bank1[*] cart_bank2[*]}] -to [get_pins -quiet -hierarchical -filter {NAME =~ *gba/cart/regReadData_reg*/D}]
set_max_delay 6.0 -datapath_only -from [get_cells -quiet -hierarchical -filter {NAME =~ *gba/cart/reg_nCS_reg* || NAME =~ *gba/cart/reg_nCS2_reg* || NAME =~ *gba/cart/reg_nRD_reg*}] -to [get_ports {cart_bank3[0] cart_bank3[1] cart_pin30}]
# nWR isn't part of the read window, and address/data are held at least 1/2 cycle (~30 ns) around
# it, so it doesn't need to be as tight as the read strobes.
set_max_delay 7.0 -datapath_only -from [get_cells -quiet -hierarchical -filter {NAME =~ *gba/cart/reg_nWR_reg*}] -to [get_ports {cart_bank3[2]}]
set_max_delay 48.0 -datapath_only -from [all_registers] -to [get_ports {cart_bank0[*] cart_bank1[*] cart_bank2[*] cart_bank0_dir cart_bank1_dir cart_bank2_dir}]
