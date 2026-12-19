"""Decode STM32L475 RCC_CSR snapshots. Flags are evidence, not a unique root cause."""
RESET_BITS={
    'FIREWALL':24,'OPTION':25,'PIN':26,'BOR':27,
    'SFT':28,'IWDG':29,'WWDG':30,'LOWPOWER':31,
}


def decode_reset(csr):
    flags=[name for name,bit in RESET_BITS.items() if csr & (1<<bit)]
    return {'reset_csr_hex':f'0x{csr:08X}','reset_flags':flags,
            'interpretation':
            'BOR can indicate power-on or brownout; PIN is not proof of a pressed button. '
            'The first captured boot may contain older accumulated flags.'}
