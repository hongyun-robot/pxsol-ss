#![allow(unexpected_cfgs)]

use solana_program::sysvar::Sysvar;

solana_program::entrypoint!(process_instruction);

pub fn process_instruction(
    program_id: &solana_program::pubkey::Pubkey,
    accounts: &[solana_program::account_info::AccountInfo],
    data: &[u8],
) -> solana_program::entrypoint::ProgramResult {
    solana_program::msg!("Hello Solana!");
    // 涉及到的账户
    let accounts_iter = &mut accounts.iter();
    // 用户的普通钱包账户 可写 需要签名
    let account_user = solana_program::account_info::next_account_info(accounts_iter)?;
    // 用户的数据账户 可写 无需签名
    let account_data = solana_program::account_info::next_account_info(accounts_iter)?;
    let _ = solana_program::account_info::next_account_info(accounts_iter)?; // Program system
    let _ = solana_program::account_info::next_account_info(accounts_iter)?; // Program sysvar rent

    // 查询系统规定的租赁豁免门槛:
    let rent_exemption = solana_program::rent::Rent::get()?.minimum_balance(data.len());

    // 来获取 pda 账户地址以及其 bump 值
    let bump_seed = solana_program::pubkey::Pubkey::find_program_address(
        &[&account_user.key.to_bytes()],
        program_id,
    )
    .1;

    if **account_data.try_borrow_lamports().unwrap() == 0 {
        // Data account is not initialized.
        solana_program::program::invoke_signed(
            &solana_program::system_instruction::create_account(
                account_user.key,
                account_data.key,
                rent_exemption,
                data.len() as u64,
                program_id,
            ),
            accounts,
            &[&[&account_user.key.to_bytes(), &[bump_seed]]],
        )?;
        // 向数据账户写入数据
        account_data.data.borrow_mut().copy_from_slice(data);
        return Ok(());
    }

    if rent_exemption > account_data.lamports() {
        solana_program::program::invoke(
            &solana_program::system_instruction::transfer(
                account_user.key,
                account_data.key,
                rent_exemption - account_data.lamports(),
            ),
            accounts,
        )?;
    }

    if rent_exemption < account_data.lamports() {
        **account_user.lamports.borrow_mut() =
            account_user.lamports() + account_data.lamports() - rent_exemption;
        **account_data.lamports.borrow_mut() = rent_exemption;
    }
    Ok(())
}
