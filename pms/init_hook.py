def pre_init_hook(env):
    # pms ships its own default pricelist (pms.main_pms_pricelist), so the
    # activation of pricelists must not create another one per company.
    ResConfig = env["res.config.settings"].with_context(
        disable_company_pricelist_creation=True
    )
    default_values = ResConfig.default_get(list(ResConfig.fields_get()))
    default_values.update({"group_product_pricelist": True})
    ResConfig.sudo().create(default_values).execute()
