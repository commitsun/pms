def migrate(cr, version):
    # The national ID type is noupdate data: its validation code still calls
    # simple_vat_check, which base_vat no longer has.
    cr.execute(
        """
        UPDATE res_partner_id_category cat
        SET validation_code = replace(
            cat.validation_code, 'simple_vat_check(', '_check_vat_number('
        )
        FROM ir_model_data imd
        WHERE imd.model = 'res.partner.id_category'
            AND imd.res_id = cat.id
            AND imd.module = 'pms_partner_identification'
            AND imd.name = 'document_type_national_id'
        """
    )
